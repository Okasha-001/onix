import os
import torch
from torch_geometric.data import Data
from torch_geometric.loader import DataLoader
import networkx as nx
import logging
from gnn_engine import FraudRingGNN  # Assuming gnn_engine.py is in the same dir

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def generate_synthetic_training_graph():
    """Generates a synthetic graph of transactions to train the fraud detection GNN."""
    logger.info("Generating synthetic graph dataset...")
    G = nx.erdos_renyi_graph(1000, 0.05)
    
    x = []
    y = []
    
    # Create features and labels
    for node in G.nodes():
        # [degree, transaction_count, risk_score, account_age, report_count]
        degree = G.degree[node]
        # Simulate some fraud rings (dense subgraphs)
        is_fraud = 1 if node % 50 == 0 or degree > 40 else 0
        
        feature = [
            float(degree),
            float(torch.rand(1) * 100 if is_fraud else torch.rand(1) * 10),
            float(torch.rand(1) * 0.9 + 0.1 if is_fraud else torch.rand(1) * 0.3),
            float(torch.rand(1) * 30 if is_fraud else torch.rand(1) * 365 + 30),
            float(torch.randint(0, 5, (1,)) if is_fraud else 0)
        ]
        
        x.append(feature)
        y.append(is_fraud)
        
    edges = list(G.edges())
    edge_index = torch.tensor(edges, dtype=torch.long).t().contiguous()
    # For undirected graphs, add reverse edges
    edge_index = torch.cat([edge_index, edge_index[[1, 0]]], dim=1)
    
    x_tensor = torch.tensor(x, dtype=torch.float)
    y_tensor = torch.tensor(y, dtype=torch.long)
    
    data = Data(x=x_tensor, edge_index=edge_index, y=y_tensor)
    return data

def train_gnn():
    logger.info("Initializing GNN Training Pipeline")
    
    data = generate_synthetic_training_graph()
    
    # Setup model
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = FraudRingGNN(num_features=5, hidden_channels=32, num_classes=2).to(device)
    data = data.to(device)
    
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=5e-4)
    criterion = torch.nn.CrossEntropyLoss()
    
    # Train/Test Split (Simple masks)
    num_nodes = data.num_nodes
    train_mask = torch.zeros(num_nodes, dtype=torch.bool)
    test_mask = torch.zeros(num_nodes, dtype=torch.bool)
    
    train_mask[:int(num_nodes * 0.8)] = True
    test_mask[int(num_nodes * 0.8):] = True
    
    logger.info("Starting Training Loop (100 Epochs)...")
    
    model.train()
    for epoch in range(1, 101):
        optimizer.zero_grad()
        out = model(data.x, data.edge_index)
        loss = criterion(out[train_mask], data.y[train_mask])
        loss.backward()
        optimizer.step()
        
        if epoch % 20 == 0:
            logger.info(f'Epoch: {epoch:03d}, Loss: {loss:.4f}')
            
    # Evaluation
    model.eval()
    out = model(data.x, data.edge_index)
    pred = out.argmax(dim=1)
    
    correct = (pred[test_mask] == data.y[test_mask]).sum()
    acc = int(correct) / int(test_mask.sum())
    logger.info(f'Test Accuracy: {acc:.4f}')
    
    # Save Model Checkpoint
    os.makedirs('checkpoints', exist_ok=True)
    torch.save(model.state_dict(), 'checkpoints/gnn_fraud_model.pth')
    logger.info("Model saved to checkpoints/gnn_fraud_model.pth")

if __name__ == "__main__":
    train_gnn()
