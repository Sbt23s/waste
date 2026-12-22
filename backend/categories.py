"""Maps any model label (COCO / Kaggle / custom) -> waste group + material."""
BIO = "Biodegradable"
DRY = "Non-Biodegradable (Dry)"

# keyword -> (group, material, disposal tip)
RULES = [
    (["organic", "biological", "banana", "apple", "orange", "broccoli", "carrot", "sandwich", "hot dog", "pizza", "donut",
      "cake", "food", "fruit", "vegetable", "leaf", "peel", "egg shell", "eggshell", "tea bag", "coffee grounds", "rice",
      "bread", "meat", "bone", "fish", "flower", "garden waste", "grass", "wood", "coconut", "husk", "potato", "tomato",
      "onion", "leftover", "compost", "manure"],
     BIO, "organic", "Green bin / compost. Can become manure."),
    (["plastic", "bottle", "cup", "toothbrush", "bag", "wrapper", "lid", "straw", "styrofoam", "thermocol", "container",
      "bottle cap", "cap", "pet", "polythene", "packet", "packaging", "sachet", "pouch", "tub", "tray", "bucket", "pipe",
      "toy", "comb", "razor", "pen", "disposable", "foam", "film", "balloon"],
     DRY, "plastic", "Rinse and put in dry-waste (plastic recycling) bin."),
    (["metal", "can", "tin", "fork", "knife", "spoon", "scissors", "aluminium", "aluminum", "steel", "foil", "pop tab", "tab",
      "iron", "copper", "wire", "nail", "screw", "key", "utensil", "pan", "pot", "spray can", "aerosol"],
     DRY, "metal", "Dry-waste / metal recycling bin."),
    (["cardboard", "paper", "book", "newspaper", "carton", "magazine", "tissue", "envelope", "box", "cup sleeve", "notebook",
      "tetra pak", "receipt", "napkin", "pamphlet"],
     DRY, "paper", "Keep dry; paper recycling bin."),
    (["glass", "wine glass", "vase", "jar", "broken glass", "bulb", "mirror"],
     DRY, "glass", "Handle carefully; glass recycling bin."),
    (["battery", "cell phone", "phone", "laptop", "keyboard", "mouse", "remote", "tv", "ewaste", "e-waste", "charger",
      "cable", "headphone", "earphone", "circuit", "computer", "monitor", "printer", "tablet", "camera", "speaker", "cd",
      "bulb led", "microwave", "oven", "toaster", "refrigerator", "hair dryer", "power bank"],
     DRY, "e-waste", "Take to an e-waste collection centre."),
    (["clothes", "textile", "cloth", "shoes", "shoe", "slipper", "sandal", "handbag", "backpack", "umbrella", "trash", "bowl",
      "cigarette", "cigar", "litter", "garbage", "waste", "rubber", "tyre", "tire", "leather", "sponge", "diaper", "mask",
      "glove", "fabric", "towel", "carpet", "mattress", "pillow", "ceramic", "brick", "rubble"],
     DRY, "other", "General dry waste bin."),
]

COLORS = {BIO: (80, 175, 76), DRY: (235, 130, 40)}  # RGB


_ACTIVE = None  # rules loaded from the DB (phase 2); None -> built-in RULES


FLAGS = {"organic": (False, False), "other": (False, False), "e-waste": (True, True)}  # material -> (recyclable, hazardous)


def flags(material):
    return FLAGS.get(material, (True, False))


def set_rules(rules, fl=None):
    """rules: list of (keywords, group, material, tip). Pass None to go back to the built-in defaults."""
    global _ACTIVE
    _ACTIVE = rules or None
    if fl is not None:
        FLAGS.clear(); FLAGS.update(fl)


def map_label(name: str):
    RULES_ = _ACTIVE or RULES
    n = name.lower().replace("_", " ").replace("-", " ")
    # whole-word-ish match first (so 'can' doesn't match 'cancel'), then substring
    words = set(n.split())
    for kws, group, material, tip in RULES_:
        for k in kws:
            if k in words or (" " in k and k in n):
                return {"group": group, "material": material, "tip": tip}
    for kws, group, material, tip in RULES_:
        if any(len(k) > 3 and k in n for k in kws):
            return {"group": group, "material": material, "tip": tip}
    return None
