# lib/ — vendored frontend assets

These files are optional copies used by PyVis/HTML exports and legacy graph widgets.
They are **not required** for core ONIX Python modules (PyQt uses WebEngine + CDN for maps).

If deleted, restore from:
- https://unpkg.com/vis-network@9.1.2/standalone/umd/vis-network.min.js
- https://unpkg.com/tom-select@2.3.1/dist/js/tom-select.complete.min.js

Do not remove this folder without checking graph HTML export features.
