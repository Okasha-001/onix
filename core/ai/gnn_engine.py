import logging
from networkx import Graph

logger = logging.getLogger(__name__)

try:
    import torch
    import torch.nn.functional as F
    HAS_TORCH = True
except ImportError:
    torch = None
    F = None
    HAS_TORCH = False
    logger.warning("PyTorch not installed. GNN Engine will run in degraded mode.")

# Note: torch_geometric requires specific C++ extensions. 
# We wrap it in try-except so the system doesn't crash if it's missing during dev.
try:
    if not HAS_TORCH:
        raise ImportError("torch is not installed")
    from torch_geometric.nn import GCNConv
    from torch_geometric.utils import from_networkx
    HAS_PYG = True
except ImportError:
    HAS_PYG = False
    logger.warning("PyTorch Geometric not installed. GNN Engine will run in degraded mode.")

BaseModule = torch.nn.Module if HAS_TORCH else object

class FraudRingGNN(BaseModule):
    def __init__(self, num_features, hidden_channels, num_classes):
        if HAS_TORCH:
            super().__init__()
        if HAS_PYG:
            self.conv1 = GCNConv(num_features, hidden_channels)
            self.conv2 = GCNConv(hidden_channels, num_classes)

    def forward(self, x, edge_index):
        if not HAS_PYG: return x
        x = self.conv1(x, edge_index)
        x = F.relu(x)
        x = F.dropout(x, p=0.5, training=self.training)
        x = self.conv2(x, edge_index)
        return x

CHECKPOINT_PATH = "checkpoints/gnn_fraud_model.pth"  # written by core/ai/train_gnn.py


class GNNEngine:
    """
    Graph Neural Network Engine
    Detects fraud rings and hidden relationships in the intelligence graph.

    Honesty guard: a GCN with random (untrained) weights outputs meaningless
    probabilities. This engine therefore only runs if the trained checkpoint
    from ``train_gnn.py`` exists — otherwise it reports that clearly and the
    caller (gnn_facade) falls back to honest heuristic community detection.
    """
    def __init__(self):
        self.model = None
        self.trained = False
        if HAS_PYG:
            import os
            # 5 features, 16 hidden, 2 classes (Fraud, Not Fraud)
            self.model = FraudRingGNN(num_features=5, hidden_channels=16, num_classes=2)
            if os.path.isfile(CHECKPOINT_PATH):
                try:
                    self.model.load_state_dict(
                        torch.load(CHECKPOINT_PATH, map_location="cpu"))
                    self.trained = True
                except Exception as exc:
                    logger.warning("GNN checkpoint load failed: %s", exc)
            self.model.eval()

    def detect_fraud_rings(self, nx_graph: Graph):
        """
        Converts a NetworkX graph to PyG Data and runs inference to find anomalous clusters.
        """
        if not HAS_PYG or len(nx_graph.nodes) == 0:
            return {"error": "PyG missing or graph empty. Cannot run GNN."}
        if not self.trained:
            return {"error": "GNN checkpoint missing — refusing to emit untrained "
                             "(random-weight) fraud probabilities. Run core/ai/train_gnn.py "
                             f"to create {CHECKPOINT_PATH}."}
            
        logger.info(f"Running GNN inference on graph with {len(nx_graph.nodes)} nodes")
        
        # Assign dummy features if none exist
        for n, data in nx_graph.nodes(data=True):
            if 'feature' not in data:
                # [degree, transaction_count, risk_score, account_age, report_count]
                data['feature'] = [nx_graph.degree[n], 0.0, 0.5, 365.0, 0.0]
                
        pyg_data = from_networkx(nx_graph, group_node_attrs=['feature'])
        
        with torch.no_grad():
            out = self.model(pyg_data.x, pyg_data.edge_index)
            probs = F.softmax(out, dim=1)
            
        # Class 1 = Fraud
        fraud_probs = probs[:, 1].numpy()
        
        results = []
        for i, node in enumerate(nx_graph.nodes()):
            if fraud_probs[i] > 0.7:
                results.append({
                    "node_id": node,
                    "fraud_probability": float(fraud_probs[i]),
                    "risk_level": "CRITICAL"
                })
                
        return {"anomalous_nodes": results, "total_scanned": len(nx_graph.nodes)}
