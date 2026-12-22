"""Folder name -> unified waste class (shared by train.py and the backend dataset importer)."""
MAP = {"biological": "organic", "organic": "organic", "o": "organic", "plastic": "plastic", "paper": "paper",
       "cardboard": "cardboard", "metal": "metal", "glass": "glass", "brown-glass": "glass", "green-glass": "glass",
       "white-glass": "glass", "battery": "ewaste", "clothes": "textile", "shoes": "textile", "trash": "trash"}
