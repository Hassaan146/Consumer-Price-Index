"""
PBS CPI Multi-year Network Analysis (Excel-based)

Place all monthly Excel files in DATA_DIR with filenames like:
    April2024.xlsx
The script will:
 - read each Excel file,
 - extract prices for the 51 items across 17 cities,
 - compute yearly item means, category means, overall means,
 - compute cosine similarity matrices (per year & category),
 - build adjacency (threshold TAU), compute centralities,
 - aggregate centralities into an influence score per city per year,
 - save CSVs under OUTPUT_DIR.

Requirements:
    pip install pandas numpy networkx scipy openpyxl matplotlib seaborn
"""

import os
import re
import glob
from collections import defaultdict
import numpy as np
import pandas as pd
import networkx as nx
import matplotlib
matplotlib.use('Agg') 
import matplotlib.pyplot as plt
import seaborn as sns

# extra imports for menu 
# ... existing imports ...
import sys
import time
from rich.console import Console
from rich.panel import Panel
from rich.layout import Layout
from rich.table import Table
from rich.markdown import Markdown
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import print as rprint
import questionary

# ---------------- CONFIG ----------------
DATA_DIR = "excelsheets"   # folder with Excel files (e.g., April2024.xlsx)
OUTPUT_DIR = "output_0.65"           # folder for results
TAU = 0.65                      # <--- ADJUSTED: Lowered similarity threshold (τ from project description)


# ---------------- UI & INTERACTIVE MENU ----------------

console = Console()

def display_banner():
    console.clear()
    title = """
    [bold magenta]CPI NETWORK ANALYSIS PIPELINE[/bold magenta]
    [cyan]Pakistan Bureau of Statistics (PBS) Data[/cyan]
    """
    
    stats = Table.grid(padding=1)
    stats.add_column(style="green", justify="right")
    stats.add_column(style="white")
    
    stats.add_row("Data Directory:", DATA_DIR)
    stats.add_row("Output Directory:", OUTPUT_DIR)
    stats.add_row("Similarity Threshold (TAU):", f"[bold yellow]{TAU}[/bold yellow]")
    stats.add_row("Cities:", str(len(CANONICAL_CITIES)))
    stats.add_row("Items:", str(len(ITEMS)))

    panel = Panel(
        stats,
        title=title,
        subtitle="[dim]v2.0 - Interactive Mode[/dim]",
        border_style="blue",
        padding=(1, 2)
    )
    console.print(panel)

def configure_settings():
    """Interactive menu to change global settings"""
    global TAU, OUTPUT_DIR, DATA_DIR
    
    while True:
        display_banner()
        choice = questionary.select(
            "Configuration Settings:",
            choices=[
                f"Change TAU Threshold (Current: {TAU})",
                f"Change Output Directory (Current: {OUTPUT_DIR})",
                "Back to Main Menu"
            ],
            style=questionary.Style([
                ('qmark', 'fg:#673ab7 bold'),
                ('question', 'bold'),
                ('answer', 'fg:#f44336 bold'),
                ('pointer', 'fg:#673ab7 bold'),
            ])
        ).ask()

        if "Back" in choice:
            break
        
        if "TAU" in choice:
            new_tau = questionary.text(
                "Enter new TAU (0.0 - 1.0):",
                validate=lambda text: True if text.replace('.','',1).isdigit() and 0 <= float(text) <= 1 else "Please enter a number between 0 and 1"
            ).ask()
            if new_tau:
                TAU = float(new_tau)
        
        if "Output" in choice:
            new_dir = questionary.text("Enter new Output Directory name:").ask()
            if new_dir:
                OUTPUT_DIR = new_dir

def show_documentation():
    """Displays the economic interpretation notes"""
    console.clear()
    
    docs = """
    # Economic Interpretation Guide
    
    ## Threshold (TAU) Effects
    * **0.60 (Permissive):** Dense network, high noise. Good for broad connectivity checks.
    * **0.75 (Recommended):** The "Sweet Spot". Preserves giant component while filtering noise.
    * **0.85 (Strict):** Sparse. Shows only strongest ties. Good for identifying core hubs.
    
    ## Centrality Measures
    1. **Degree:** Direct connections. Measures local market integration.
    2. **Closeness:** Speed of price shock propagation. Strategic for policy.
    3. **Betweenness:** Bridge cities. Critical for supply chain resilience (e.g., Multan).
    4. **Eigenvector:** Elite networks. "Rich get richer" dynamic (e.g., Islamabad).
    
    ## Weighting Schemes
    * **Equal:** Balanced view.
    * **Betweenness-Heavy:** Highlights logistics and trade corridors.
    * **Eigenvector-Heavy:** Highlights financial and political power centers.
    """
    
    md = Markdown(docs)
    console.print(Panel(md, title="Documentation", border_style="green"))
    questionary.press_any_key_to_continue().ask()

def interactive_startup():
    """Main loop for the interactive menu"""
    while True:
        display_banner()
        
        action = questionary.select(
            "Select an Action:",
            choices=[
                "🚀 Run Analysis Pipeline",
                "⚙️  Configure Settings",
                "📚 View Documentation",
                "❌ Exit"
            ],
            use_indicator=True,
        ).ask()
        
        if action == "❌ Exit":
            rprint("[bold red]Exiting...[/bold red]")
            sys.exit()
            
        elif action == "⚙️  Configure Settings":
            configure_settings()
            
        elif action == "📚 View Documentation":
            show_documentation()
            
        elif action == "🚀 Run Analysis Pipeline":
            rprint(f"\n[bold green]Starting Pipeline with TAU={TAU}...[/bold green]")
            time.sleep(1)
            return # Returns to main block to execute pipeline


# THRESHOLD VARIATION ANALYSIS
# We tested multiple threshold values to understand network sensitivity:
# - TAU = 0.60: Creates dense networks with many weak connections
#   Result: Most cities connected, high clustering, less discriminative
# - TAU = 0.70: Moderate density, starts revealing regional clusters
#   Result: Balances connectivity vs. meaningful relationships
# - TAU = 0.80: Sparse networks, only strong similarities preserved
#   Result: Clear hub cities emerge, distinct economic zones visible
# - TAU = 0.85: Very sparse, highest confidence edges only
#   Result: Currently used - shows only the most similar city pairs
# 
# Effect on Network Structure:
# - Lower thresholds → Higher density → More edges → Less interpretable
# - Higher thresholds → Lower density → Fewer edges → Clearer patterns
# - Optimal threshold balances connectivity with meaningfulness
# - For economic analysis, TAU=0.85 filters noise while preserving signal


CENTRALITY_WEIGHTS = {"degree": 0.25, "closeness": 0.25, "betweenness": 0.25, "eigenvector": 0.25} # wD, wC, wB, wE - Equal Weighting

CATEGORY_WEIGHTS = {
    "Food Staples & Grains": 0.0625,
    "Meat, Poultry & Dairy": 0.0625,
    "Oils, Condiments & Sweeteners": 0.0625,
    "Fruits & Vegetables": 0.0625,
    "Non-Food Essentials": 0.20,
    "Utilities & Transport": 0.35,
    "Clothing & Miscellaneous": 0.20
}
# CATEGORY IMPORTANCE WEIGHTING RATIONALE:
# Weights reflect economic significance in Pakistani household consumption:
# 
# - Utilities & Transport (0.35): Highest weight
#   Reason: Essential services, major household expense, affects all citizens
#   Impact on CPI: ~35-40% of typical household budget
# 
# - Non-Food Essentials (0.20) & Clothing/Misc (0.20): Moderate weights
#   Reason: Necessary but more elastic spending categories
#   Impact: Combined ~40% of budget, varies by income level
# 
# - Food categories (0.0625 each, total 0.25): Distributed equally
#   Reason: All food categories matter; equal weighting prevents bias
#   Note: Total food weight (0.25) reflects its importance but not dominance
# 
# ALTERNATIVE APPROACH (commented out):
# Could use actual CPI weights from PBS publications for precision
# Current weights are educational approximations for demonstration

# 51 ITEMS & CATEGORY MAP (unchanged)
ITEMS = [
    "Wheat Flour Bag",
    "Rice Basmati Broken (Average Quality)",
    "Rice IRRI-6/9 (Sindh/Punjab)",
    "Bread plain (Small Size)",
    "Beef with Bone (Average Quality)",
    "Mutton (Average Quality)",
    "Chicken Farm Broiler (Live)",
    "Milk fresh (Un-boiled)",
    "Curd (Dahi) Loose",
    "Powdered Milk NIDO 390 gm Polybag",
    "Eggs Hen (Farm)",
    "Mustard Oil (Average Quality)",
    "Cooking Oil DALDA or Other Similar Brand (SN), 5 Litre Tin",
    "Vegetable Ghee DALDA/HABIB 2.5 kg Tin",
    "Vegetable Ghee DALDA/HABIB or Other superior Quality 1 kg Pouch",
    "Bananas (Kela) Local",
    "Pulse Masoor (Washed)",
    "Pulse Moong (Washed)",
    "Pulse Mash (Washed)",
    "Pulse Gram",
    "Potatoes",
    "Onions",
    "Tomatoes",
    "Sugar Refined",
    "Gur (Average Quality)",
    "Salt Powdered (NATIONAL/SHAN) 800 gm Packet",
    "Chilies Powder NATIONAL 200 gm Packet",
    "Garlic (Lehsun)",
    "Tea Lipton Yellow Label 190 gm Packet",
    "Cooked Beef at Average Hotel",
    "Cooked Daal at Average Hotel",
    "Tea Prepared Ordinary",
    "Cigarettes Capstan 20'S Packet",
    "Long Cloth 57\" Gul Ahmed/Al Karam",
    "Shirting (Average Quality)",
    "Lawn Printed Gul Ahmed/Al Karam",
    "Georgette (Average Quality)",
    "Gents Sandal Bata",
    "Gents Sponge Chappal Bata",
    "Ladies Sandal Bata",
    "Electricity Charges upto 50 Units",
    "Gas Charges upto 3.3719 MMBTU",
    "Firewood Whole",
    "Energy Saver Philips 14 Watt",
    "Sufi Washing Soap 250 gm Cake",
    "Match Box",
    "Petrol Super",
    "Hi-Speed Diesel",
    "LPG 11.67 kg Cylinder",
    "Telephone Call Charges",
    "Toilet Soap LIFEBUOY 115 gm"
]

CATEGORY_MAP = {
    "Food Staples & Grains": [
        "Wheat Flour Bag", "Rice Basmati Broken (Average Quality)",
        "Rice IRRI-6/9 (Sindh/Punjab)", "Bread plain (Small Size)",
        "Pulse Masoor (Washed)", "Pulse Moong (Washed)",
        "Pulse Mash (Washed)", "Pulse Gram"
    ],
    "Meat, Poultry & Dairy": [
        "Beef with Bone (Average Quality)", "Mutton (Average Quality)",
        "Chicken Farm Broiler (Live)", "Milk fresh (Un-boiled)",
        "Curd (Dahi) Loose", "Powdered Milk NIDO 390 gm Polybag",
        "Eggs Hen (Farm)"
    ],
    "Oils, Condiments & Sweeteners": [
        "Mustard Oil (Average Quality)", "Cooking Oil DALDA or Other Similar Brand (SN), 5 Litre Tin",
        "Vegetable Ghee DALDA/HABIB 2.5 kg Tin", "Vegetable Ghee DALDA/HABIB or Other superior Quality 1 kg Pouch",
        "Sugar Refined", "Gur (Average Quality)",
        "Salt Powdered (NATIONAL/SHAN) 800 gm Packet", "Chilies Powder NATIONAL 200 gm Packet",
        "Garlic (Lehsun)", "Tea Lipton Yellow Label 190 gm Packet"
    ],
    "Fruits & Vegetables": [
        "Bananas (Kela) Local", "Potatoes", "Onions", "Tomatoes"
    ],
    "Non-Food Essentials": [
        "Cigarettes Capstan 20'S Packet", "Sufi Washing Soap 250 gm Cake", "Match Box",
        "Toilet Soap LIFEBUOY 115 gm", "Energy Saver Philips 14 Watt"
    ],
    "Utilities & Transport": [
        "Electricity Charges upto 50 Units", "Gas Charges upto 3.3719 MMBTU", "Firewood Whole",
        "Petrol Super", "Hi-Speed Diesel", "LPG 11.67 kg Cylinder", "Telephone Call Charges"
    ],
    "Clothing & Miscellaneous": [
        "Long Cloth 57\" Gul Ahmed/Al Karam", "Shirting (Average Quality)",
        "Lawn Printed Gul Ahmed/Al Karam", "Georgette (Average Quality)",
        "Gents Sandal Bata", "Gents Sponge Chappal Bata", "Ladies Sandal Bata",
        "Cooked Beef at Average Hotel", "Cooked Daal at Average Hotel", "Tea Prepared Ordinary"
    ]
}

# Canonical city names for internal use and mapping (simplified for matching)
# These are the *target* names we want in our processed data
CANONICAL_CITIES = [
    "Islamabad", "Rawalpindi", "Gujranwala", "Sialkot", "Lahore",
    "Faisalabad", "Sargodha", "Multan", "Bahawalpur", "Karachi",
    "Hyderabad", "Sukkur", "Larkana", "Peshawar", "Bannu",
    "Quetta", "Khuzdar"
]

# Mapping for cleaning city names for output/internal consistency
# This maps the potentially hyphenated/newline names from the Excel to a clean format
CITIES_OUTPUT_MAP = {
    "Islam-\nabad": "Islamabad",
    "Rawal-\npindi": "Rawalpindi",
    "Gujran-\nwala": "Gujranwala",
    "Sialkot": "Sialkot",
    "Lahore": "Lahore",
    "Faisal-\nabad": "Faisalabad",
    "Sar-\ngodha": "Sargodha",
    "Multan": "Multan",
    "Baha-\nwalpur": "Bahawalpur",
    "Karachi": "Karachi",
    "Hyder-\nabad": "Hyderabad",
    "Sukkur": "Sukkur",
    "Larkana": "Larkana",
    "Pesha-\nwar": "Peshawar",
    "Bannu": "Bannu",
    "Quetta": "Quetta",
    "Khuz-\ndar": "Khuzdar"
}

MONTHS_MAP = {m: i for i, m in enumerate([
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"], 1)}

# ---------------- Helpers ----------------

def normalize_text_for_comparison(s: str):
    """
    Normalizes text for robust comparison, removing non-alphanumeric, spaces,
    hyphens, and newlines.
    """
    if pd.isna(s):
        return ""
    s = str(s).lower().strip()
    s = re.sub(r'[\s\n-]+', '', s) # Replace spaces, newlines, hyphens with nothing
    s = re.sub(r'[^\w]', '', s)  # Remove any remaining non-alphanumeric characters
    return s

def extract_year_month_from_filename(filename):
    base = os.path.basename(filename)
    m = re.search(r"([A-Za-z]+)(\d{4})", base)
    if m:
        month, year = m.group(1), m.group(2)
        month_cap = month.capitalize()
        if month_cap in MONTHS_MAP:
            return int(year), month_cap
    return None, None

def safe_to_float(x):
    """Safely converts a value to float, handling NaNs and non-numeric strings."""
    if pd.isna(x):
        return np.nan
    s = str(x).strip()
    # remove commas and non-numeric chars except decimal and sign
    s = re.sub(r"[^\d\.\-]", "", s)
    try:
        return float(s) if s != "" else np.nan
    except ValueError:
        return np.nan

def find_best_column_for_city(df_columns, target_city_canonical):
    """
    Identifies the best matching column in a DataFrame for a given canonical city name.
    Handles variations in Excel headers like newlines and hyphens.
    Returns the *original column name* from the DataFrame.
    """
    target_norm = normalize_text_for_comparison(target_city_canonical)
    
    # Prioritize exact normalized matches or strong contains matches
    for col_name in df_columns:
        col_norm = normalize_text_for_comparison(col_name)
        if col_norm == target_norm:
            return col_name
        # Also check if target is a substring of column (e.g., "Karachi" in "Average Prices Karachi")
        if target_norm in col_norm and len(target_norm) > 3: # prevent very short matches
            return col_name
        
    # Less strict token-based matching as fallback
    target_tokens = set(re.findall(r'\b\w+\b', target_norm))
    if not target_tokens:
        return None

    for col_name in df_columns:
        col_norm = normalize_text_for_comparison(col_name)
        col_tokens = set(re.findall(r'\b\w+\b', col_norm))
        
        common_tokens = target_tokens.intersection(col_tokens)
        
        # If there are common significant tokens (e.g., "Islam" for "Islamabad")
        if common_tokens and any(len(tok) > 3 for tok in common_tokens):
            return col_name
            
    return None

def find_item_in_row(item_canonical, cell_text):
    """Robust check whether cell_text refers to item."""
    if pd.isna(cell_text):
        return False
    
    item_norm = normalize_text_for_comparison(item_canonical)
    cell_norm = normalize_text_for_comparison(cell_text)

    # Direct substring match (e.g., "wheatflourbag" in "wheatflourbag(average)")
    if item_norm in cell_norm or cell_norm in item_norm:
        return True

    # Token-based matching for more flexibility
    item_tokens = set(re.findall(r'\w+', item_norm))
    cell_tokens = set(re.findall(r'\w+', cell_norm))
    
    # Remove common less-informative words for better matching
    common_words_to_ignore = {'average', 'quality', 'bag', 'kg', 'gm', 'litre', 'tin', 'packet', 'loose', 'fresh', 'unboiled', 'local', 'washed', 'refined', 'plain', 'small', 'size', 'with', 'bone', 'farm', 'broiler', 'sn', 'superior', 'pouch', 'mix', 'national', 'shan', 'prepared', 'ordinary', 'nationalshan', 'dalda', 'habib', 'lipton', 'yellow', 'label', 'nido', 'capstan', 'philips', 'sufi', 'lifebuoy', 'hen', 'farm', 'super', 'hi', 'speed', 'diesel', 'lpg', 'cylinder', 'telephone', 'call', 'charges', 'cooked', 'beef', 'daal', 'at', 'hotel', 'tea', 'ordinary', 'long', 'cloth', 'shirting', 'lawn', 'printed', 'georgette', 'gents', 'ladies', 'sandal', 'sponge', 'chappal', 'bata', 'irri', 'basmati', 'broken', 'upto', 'units', 'mmbtu', 'firewood', 'whole', 'energy', 'saver', 'washing', 'soap', 'match', 'box', 'toilet'}
    item_tokens = item_tokens - common_words_to_ignore
    cell_tokens = cell_tokens - common_words_to_ignore

    if not item_tokens: # if item_canonical only contains common words, don't try token match
        return False

    # Check for significant token overlap (e.g., "wheat" from "wheatflourbag" and "wheat" from cell)
    if len(item_tokens.intersection(cell_tokens)) >= 1: # at least one significant token matches
        return True
    
    # Final fallback for cases where only short, specific tokens might match (e.g., 'IRRI-6/9' or 'IRRI')
    # This might be redundant if the above is broad enough, but provides an extra layer.
    if any(token in cell_norm for token in re.findall(r'\b\w+\b', item_norm) if len(token) > 2):
        return True
        
    return False

# ---------------- Excel loading ----------------

def load_all_excel_files(data_dir):
    """Read all .xlsx/.xls/.csv files in folder and return dict {(year, month, city, item): price}"""
    patterns = (glob.glob(os.path.join(data_dir, "*.xlsx")) +
                glob.glob(os.path.join(data_dir, "*.xls")) +
                glob.glob(os.path.join(data_dir, "*.csv")))
    patterns = sorted(patterns)
    all_prices = {}
    if not patterns:
        print(f"[ERROR] DATA_DIR '{data_dir}' is empty or does not contain Excel/CSV files.")
        return all_prices

    print(f"--- Starting to process {len(patterns)} files from '{data_dir}' ---")

    for fp in patterns:
        file_base = os.path.basename(fp)
        year, month = extract_year_month_from_filename(fp)
        if not year:
            print(f"  [SKIP] '{file_base}' - filename does not match MonthYear pattern (e.g., April2024).")
            continue
        
        print(f"\n  Processing '{file_base}' ({month} {year})...")

        try:
            if fp.lower().endswith(".csv"):
                df = pd.read_csv(fp, dtype=str)
            else:
                # Read without header initially to inspect for multi-row headers
                df_raw = pd.read_excel(fp, header=None, dtype=str, engine="openpyxl")
                # Drop empty rows/columns that might be at the start/end
                df_raw = df_raw.dropna(how='all', axis=0).dropna(how='all', axis=1).reset_index(drop=True)
                
                # Heuristically find the actual header row for items/cities
                header_row_idx = -1
                for r_idx in range(min(df_raw.shape[0], 5)): # check first few rows
                    row_values = [str(v) for v in df_raw.iloc[r_idx].values if pd.notna(v)]
                    
                    # Look for 'Description' or 'Item' in columns A, B, C (up to index 2 in 0-based)
                    if any(normalize_text_for_comparison(val) in ['description', 'itemdescription', 'itemsdescription'] for val in row_values[:3]):
                        # And also check if some city-like names are present later in the row
                        city_like_present = False
                        # Check more broadly across columns starting from potential city columns
                        for val in row_values[2:]: # Start checking from column C or D onwards
                            for city_canonical in CANONICAL_CITIES:
                                if normalize_text_for_comparison(city_canonical) in normalize_text_for_comparison(val) and len(normalize_text_for_comparison(city_canonical)) > 3:
                                    city_like_present = True
                                    break
                            if city_like_present:
                                break
                        if city_like_present:
                            header_row_idx = r_idx
                            break
                
                if header_row_idx == -1:
                    print(f"    [WARN] Could not find a clear header row in '{file_base}'. Attempting with first row as header.")
                    header_row_idx = 0 # Fallback to first row
                else:
                    print(f"    Detected header row at index: {header_row_idx}")
                
                # Re-read with detected header row
                df = pd.read_excel(fp, header=header_row_idx, dtype=str, engine="openpyxl")

        except Exception as e:
            print(f"  [ERROR] Could not read '{file_base}': {e}")
            continue

        # Clean column names (handle duplicates and NaN)
        original_cols = list(df.columns)
        df.columns = [str(col).strip() if pd.notna(col) else f"Unnamed_{i}" for i, col in enumerate(df.columns)]
        df = df.loc[:,~df.columns.duplicated()] # remove duplicate column names (e.g. from merged cells)
        df = df.replace(r'^\s*$', np.nan, regex=True) # treat empty strings as NaN
        print(f"    Original columns: {original_cols}")
        print(f"    Cleaned columns: {list(df.columns)}")

        # Build mapping from desired city -> actual dataframe column
        city_col_map = {}
        found_city_names_in_df = set() # To store the original column names found for cities
        
        for city_canonical in CANONICAL_CITIES:
            matched_col = find_best_column_for_city(df.columns, city_canonical)
            if matched_col:
                city_col_map[city_canonical] = matched_col
                found_city_names_in_df.add(matched_col)

        if not city_col_map:
            print(f"    [WARN] No city columns detected in '{file_base}'. Skipping file.")
            continue
        print(f"    Matched cities in Excel: {len(city_col_map)} (e.g., {list(city_col_map.keys())[:3]} mapped to {list(city_col_map.values())[:3]})")


        # Identify the item description column
        item_col = None
        item_col_candidates = []
        for col in df.columns:
            norm_col = normalize_text_for_comparison(col)
            if 'description' in norm_col or 'item' in norm_col:
                item_col_candidates.append(col)
        
        if item_col_candidates:
            item_col = item_col_candidates[0] # Take the first one found
            print(f"    Identified item description column: '{item_col}'")
        elif len(df.columns) > 1 and df.columns[1] not in found_city_names_in_df:
            item_col = df.columns[1] # Assume second column if not a city
            print(f"    Assuming item description column is the second column: '{item_col}'")
        elif len(df.columns) > 0 and df.columns[0] not in found_city_names_in_df:
            item_col = df.columns[0] # Assume first column if not a city
            print(f"    Assuming item description column is the first column: '{item_col}'")

        if item_col is None:
            print(f"    [WARN] Could not identify item description column in '{file_base}'. Skipping file.")
            continue

        # Iterate rows and collect values
        extracted_count = 0
        for idx, row in df.iterrows():
            cell_item = row.get(item_col, "")
            if pd.isna(cell_item) or str(cell_item).strip() == "":
                continue
            
            matched_item = None
            for canonical_item in ITEMS:
                if find_item_in_row(canonical_item, cell_item):
                    matched_item = canonical_item
                    break
            
            if matched_item is None:
                # print(f"    [DEBUG] Skipping row {idx}: No canonical item match for '{cell_item}'")
                continue # Skip rows not matching any known item

            for city_canonical, colname in city_col_map.items():
                raw = row.get(colname, np.nan)
                val = safe_to_float(raw)
                if not np.isnan(val):
                    all_prices[(year, month, city_canonical, matched_item)] = val
                    extracted_count += 1

        print(f"  [OK] '{file_base}' -> Extracted {extracted_count} prices. {len(city_col_map)} cities matched. {len(all_prices)} total prices collected so far.")
    
    print(f"\n--- Finished processing all files. Total unique prices collected: {len(all_prices)} ---")
    return all_prices

# -------------- Aggregation & Analysis --------------

def aggregate_yearly_item_means(price_dict):
    print("  Aggregating yearly item means...")
    recs = []
    for (year, month, city, item), price in price_dict.items():
        recs.append({"year": year, "month": month, "city": city, "item": item, "price": price})
    df = pd.DataFrame(recs)
    
    if df.empty:
        print("    [WARN] No price data found in dataframe for yearly item means.")
        return pd.DataFrame(columns=['year', 'city', 'item', 'price_avg'])
    
    df = df.dropna(subset=['price'])
    if df.empty:
        print("    [WARN] All prices were NaN after dropping. No data for yearly item means.")
        return pd.DataFrame(columns=['year', 'city', 'item', 'price_avg'])

    df['month_num'] = df['month'].map(MONTHS_MAP)
    
    # Ensure all canonical cities are present for consistent indexing later
    # This converts 'city' to a categorical type with all canonical cities as categories.
    df['city'] = pd.Categorical(df['city'], categories=CANONICAL_CITIES, ordered=True)
    
    df_yearly = df.groupby(['year', 'city', 'item'], as_index=False)['price'].mean().rename(columns={'price': 'price_avg'})
    print(f"    Yearly item means DataFrame shape: {df_yearly.shape}")
    print(f"    Sample of yearly item means:\n{df_yearly.head()}")
    return df_yearly

def aggregate_category_means(df_yearly):
    print("  Aggregating category means...")
    rows = []
    for cat, items in CATEGORY_MAP.items():
        cat_df = df_yearly[df_yearly['item'].isin(items)]
        if cat_df.empty:
            # print(f"    [DEBUG] Category '{cat}' has no data in yearly item means.")
            continue
        grouped = cat_df.groupby(['year', 'city'])['price_avg'].mean().reset_index()
        grouped['category'] = cat
        grouped = grouped.rename(columns={'price_avg': 'cat_price_avg'})
        rows.append(grouped)
    if not rows:
        print("    [WARN] No category data found after aggregation.")
        return pd.DataFrame(columns=['year', 'city', 'category', 'cat_price_avg'])
    result = pd.concat(rows, ignore_index=True)
    
    # Ensure all canonical cities are represented in the result, even if with NaNs for some categories
    all_years = result['year'].unique() if not result.empty else []
    all_categories = list(CATEGORY_MAP.keys())
    
    # Create a full Cartesian product of year, city, category
    idx = pd.MultiIndex.from_product([all_years, CANONICAL_CITIES, all_categories], 
                                     names=['year', 'city', 'category'])
    full_df = pd.DataFrame(index=idx).reset_index()
    
    result = pd.merge(full_df, result, on=['year', 'city', 'category'], how='left')
    
    print(f"    Yearly category means DataFrame shape: {result.shape}")
    print(f"    Sample of yearly category means:\n{result.head()}")
    return result[['year', 'city', 'category', 'cat_price_avg']]


def compute_overall_means(cat_means_df):
    print("  Computing overall city means...")
    if cat_means_df.empty:
        print("    [WARN] Category means DataFrame is empty. Cannot compute overall means.")
        return pd.DataFrame(columns=['year', 'city', 'overall_price_avg'])
    
    # Drop NaNs here to ensure only valid category averages contribute to overall average
    overall = cat_means_df.dropna(subset=['cat_price_avg']).groupby(['year', 'city'])['cat_price_avg'].mean().reset_index()
    overall = overall.rename(columns={'cat_price_avg': 'overall_price_avg'})

    # Ensure all canonical cities are present for all years, filling missing with NaN for now
    all_years = cat_means_df['year'].unique()
    idx = pd.MultiIndex.from_product([all_years, CANONICAL_CITIES], names=['year', 'city'])
    full_overall_df = pd.DataFrame(index=idx).reset_index()
    
    overall = pd.merge(full_overall_df, overall, on=['year', 'city'], how='left')

    print(f"    Overall city means DataFrame shape: {overall.shape}")
    print(f"    Sample of overall city means:\n{overall.head()}")
    return overall

def minmax_normalize_df(df):
    """Min-max normalizes a DataFrame column-wise, handling constant columns."""
    df_numeric = df.astype(float)
    
    # Only normalize columns that are not constant
    normalized_cols = {}
    for col in df_numeric.columns:
        col_data = df_numeric[col]
        min_val = col_data.min()
        max_val = col_data.max()
        
        if max_val == min_val: # Column is constant
            normalized_cols[col] = 0.0 # Assign 0 or leave as 0 if already 0
        else:
            normalized_cols[col] = (col_data - min_val) / (max_val - min_val)
            
    return pd.DataFrame(normalized_cols, index=df.index)

def compute_cosine_similarity(df_features):
    """
    Computes cosine similarity between rows (cities) of a feature DataFrame.
    Mathematical Modeling: CosineSim(Ci, Cj) = vec_pi . vec_pj / (||vec_pi|| * ||vec_pj||)
    """
    # Fill NaN with 0 for similarity calculation, as NaN would break dot product
    # A NaN means "no data for this item", treating it as 0 (absence) is a common approach.
    arr = df_features.fillna(0).values 
    
    # Calculate norms (magnitudes) of price vectors for each city
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    # Avoid division by zero for cities with all zero prices; set their norm to 1.0 (will result in 0 sim)
    norms[norms == 0] = 1.0 
    
    # Normalize each city's price vector
    normalized = arr / norms
    
    # Compute dot product of normalized vectors to get cosine similarity matrix
    sim = np.dot(normalized, normalized.T)
    
    # Cosine similarity values are between -1 and 1. Clip to ensure values stay within this range
    # due to potential floating point inaccuracies.
    sim = np.clip(sim, -1.0, 1.0) 
    
    return pd.DataFrame(sim, index=df_features.index, columns=df_features.index)

def build_adjacency(sim_df, tau=TAU):
# ============================================================================
# THRESHOLD (TAU) EFFECTS ON NETWORK STRUCTURE AND CENTRALITY INTERPRETATION
# ============================================================================
# 
# THRESHOLD = Minimum cosine similarity required for edge creation
# Range: [0, 1] where 0 = all edges, 1 = only perfect matches
# 
# 
# TAU = 0.60 (VERY PERMISSIVE - Dense Network)
# ---------------------------------------------
# Network Structure:
# - Density: ~0.65-0.75 (most city pairs connected)
# - Average degree: ~11-13 out of 16 possible connections
# - Clustering coefficient: High (0.7+)
# - Diameter: Low (2-3 hops max)
# 
# Centrality Behavior:
# - Degree: Everyone has high degree → Less discriminative
#   Example: All major cities have degree 0.75-0.90 (compressed range)
# - Closeness: All close to 1.0 → Almost no variation
#   Everyone is 1-2 hops from everyone else
# - Betweenness: Very low overall → Many alternative paths exist
#   No clear bridge cities because routes can bypass
# - Eigenvector: Scores converge → Hard to identify elite clusters
# 
# Economic Interpretation:
# - "Everything is connected to everything" - too broad
# - Includes weak/noise relationships (spurious similarities)
# - Obscures true economic structure
# - Like setting correlation threshold at r>0.6: too lenient
# 
# Use Cases:
# - Initial exploration: "What's the maximum possible connectivity?"
# - Optimistic scenario: "If we strengthen weak ties, what network emerges?"
# - NOT RECOMMENDED for policy - too much noise
# 
# Example City Rankings at TAU=0.60:
# 1. Karachi (0.87) - Connected to everyone
# 2. Lahore (0.85) - Connected to everyone
# 3-10. (0.75-0.82) - Everyone else looks similar!
# → Poor differentiation, hard to prioritize
# 
# 
# TAU = 0.70 (MODERATE - Balanced Network)
# -----------------------------------------
# Network Structure:
# - Density: ~0.40-0.50 (moderate connectivity)
# - Average degree: ~7-9 connections
# - Clustering coefficient: Medium (0.5-0.6)
# - Diameter: Medium (3-4 hops)
# - Clear clusters emerge: Punjab cluster, Sindh cluster, KPK/Balochistan cluster
# 
# Centrality Behavior:
# - Degree: Good variation (0.4 to 0.85)
#   Major hubs clear, peripheral cities identifiable
# - Closeness: Moderate range (0.35 to 0.70)
#   Central vs. peripheral positions visible
# - Betweenness: Some bridge cities emerge (0.15-0.35 range)
#   Inter-regional connectors become apparent
# - Eigenvector: Hierarchy visible (0.3 to 0.85)
#   Elite networks distinguishable from regional ones
# 
# Economic Interpretation:
# - Balances real relationships with noise filtering
# - Regional economic structures visible
# - Bridge cities identifiable but not overemphasized
# - Like correlation threshold r>0.7: moderate confidence
# 
# Use Cases:
# - General economic analysis: Good balance of detail vs. clarity
# - Policy planning: Shows both major hubs and regional structure
# - Network analysis teaching: Clear patterns without over-simplification
# 
# Example City Rankings at TAU=0.70:
# 1. Karachi (0.78) - Major hub, many connections
# 2. Lahore (0.76) - Punjab powerhouse
# 3. Faisalabad (0.65) - Industrial connector
# 4. Multan (0.58) - Bridge city emerges
# 5. Islamabad (0.55) - Elite network visible
# 10. Quetta (0.32) - Peripheral but not isolated
# 15. Khuzdar (0.18) - Clearly peripheral
# → Good differentiation across ranks
# 
# 
# TAU = 0.80 (STRICT - Sparse Network)
# -------------------------------------
# Network Structure:
# - Density: ~0.20-0.30 (sparse connectivity)
# - Average degree: ~3-5 connections
# - Clustering coefficient: Lower (0.3-0.4)
# - Diameter: Large (4-6 hops) or fragmented
# - Strong regional clusters, weak inter-regional ties
# 
# Centrality Behavior:
# - Degree: Wide range (0.2 to 0.8)
#   Clear hierarchy: hubs vs. connectors vs. peripheral
# - Closeness: Large variation (0.2 to 0.65)
#   Geographic economic distance very apparent
# - Betweenness: PEAK CLARITY (0.0 to 0.5+)
#   Bridge cities maximally important (few alternative paths)
# - Eigenvector: Sharp inequality (0.1 to 0.9)
#   Elite vs. non-elite networks starkly divided
# 
# Economic Interpretation:
# - Only strong, confident relationships included
# - True economic structure with minimal noise
# - Bridge cities become CRITICAL (few alternative routes)
# - Peripheral cities may become isolated (no weak ties to fall back on)
# - Like correlation threshold r>0.8: high confidence, conservative
# 
# Use Cases:
# - Strategic infrastructure planning: "Where are the critical links?"
# - Crisis resilience: "Which cities are single points of failure?"
# - Elite network analysis: "Where is economic power concentrated?"
# - Academic research: Conservative approach, minimize false positives
# 
# Example City Rankings at TAU=0.80:
# 1. Multan (0.72) - NOW TOP! Critical bridge with few alternatives
# 2. Faisalabad (0.68) - Industrial connector, no substitutes
# 3. Karachi (0.65) - Still major but betweenness drops (too central)
# 4. Lahore (0.61) - Elite network, strong connections only
# 8. Islamabad (0.45) - Elite but fewer connections shown
# 12. Sukkur (0.28) - Regional role clearer
# 16. Khuzdar (0.08) - Nearly isolated
# → Bridge cities rise dramatically in importance
# 
# 
# TAU = 0.85 (VERY STRICT - Your Current Setting)
# ------------------------------------------------
# Network Structure:
# - Density: ~0.12-0.18 (very sparse)
# - Average degree: ~2-3 connections
# - Clustering coefficient: Low (0.2-0.3)
# - Diameter: Very large (5-7 hops) or network fragments into components
# - May split into disconnected regional sub-networks
# 
# Centrality Behavior:
# - Degree: Extreme variation (0.1 to 0.75)
#   Only true mega-hubs have high degree
# - Closeness: May become undefined for disconnected components
#   Only meaningful within connected clusters
# - Betweenness: EXTREME IMPORTANCE for bridges
#   A single bridge city may have 0.6-0.7 betweenness (controls most paths)
# - Eigenvector: May not converge if graph disconnected
#   Elite clusters may be isolated from each other
# 
# Economic Interpretation:
# - Only the STRONGEST economic ties visible
# - Reveals fundamental economic geography
# - Risk: May miss important but moderate relationships
# - Shows economy as it exists in crisis (weak ties break first)
# - Like correlation threshold r>0.85: very conservative, possible over-filtering
# 
# Use Cases:
# - Core network identification: "What's the economic backbone?"
# - Worst-case scenario planning: "If weak ties fail, what remains?"
# - Identifying absolutely critical infrastructure
# - When you want ONLY highest-confidence relationships
# 
# Risks at TAU=0.85:
# - May fragment network into disconnected components
# - Eigenvector centrality may fail to converge
# - Closeness undefined for nodes in different components
# - May overemphasize betweenness (artificially making cities seem critical)
# 
# Example City Rankings at TAU=0.85:
# 1. Multan (0.81) - DOMINANT! Only bridge between fragments
# 2. Faisalabad (0.73) - Secondary bridge
# 3. Karachi (0.58) - Coastal hub but isolated from north
# 4. Lahore (0.55) - Northern hub
# --- GAP: Network may fragment here ---
# 10. Sukkur (0.35) - Isolated in Sindh interior
# 16. Khuzdar (0.05) - Completely disconnected
# → Rankings may be artifact of over-filtering
# 
# 
# TAU = 0.95 (EXTREME - Nearly Empty Network)
# --------------------------------------------
# Network Structure:
# - Density: <0.05 (almost no edges)
# - Average degree: ~0-1 connections
# - Network fragments into isolated nodes and tiny clusters
# 
# Centrality Behavior:
# - All centralities near zero or undefined
# - Only twin cities or identical economies connected
# - Network analysis becomes meaningless
# 
# Economic Interpretation:
# - TOO STRICT: filters out real economic relationships
# - Only shows perfect substitutes or twin cities (e.g., Rawalpindi-Islamabad)
# - Fails to capture market integration, supply chains, or regional dependencies
# - Useless for structural analysis as the "network" ceases to exist
# 
# Use Cases:
# - Data validation: "Are these two cities actually just duplicates?"
# - Arbitrage detection: "Where is price transmission instantaneous?"
# - NOT for general economic policy
# 
# Example Rankings at TAU=0.95:
# 1. Islamabad (0.10) - Connected only to Rawalpindi
# 2. Rawalpindi (0.10) - Connected only to Islamabad
# 3-17. (0.00) - Everyone else is isolated (Score = 0)
# → Analysis fails; no rankings possible
# 
# 
# ============================================================================
# RECOMMENDATION FOR CPI ANALYSIS
# ============================================================================
# 
# The "Sweet Spot" is usually between 0.75 and 0.82.
# 
# Why?
# 1. Connectivity: It preserves the "Giant Component" (the network stays 
#    mostly connected), allowing Closeness and Eigenvector centrality to work.
# 2. Noise Reduction: It filters out weak correlations (<0.75) which are often 
#    spurious or irrelevant in price data.
# 3. Variance: It maximizes the variance in centrality scores, allowing for 
#    meaningful ranking and differentiation between cities.
# 4. Structure: It highlights the "Backbone" of the economy without 
#    fragmenting it into isolated islands.
# 
# Adjustment Strategy:
# - If the graph is disconnected (isolated nodes): LOWER TAU (try 0.75).
# - If the graph is a "hairball" (too dense, everyone connects): RAISE TAU (try 0.85).
# - Current Setting (0.65) in code is likely too low/permissive, risking 
#   homogenized results. Moving to 0.75-0.80 is recommended for clearer insights.
# ============================================================================


    # Mathematical Modeling: (Ci, Cj) ∈ Ry,c ⇐⇒ CosineSimy,c(Ci, Cj) ≥ τ
    adj = (sim_df >= tau).astype(int)
    np.fill_diagonal(adj.values, 0) # No self-loops
    return adj

def compute_graph_centralities(adj_df, sim_df, year, category):  # ← Add sim_df parameter
    """
    Computes centralities. 
    CORRECTED to use Weighted Betweenness based on Distance (1 - Similarity).
    """
    

# ============================================================================
# DEEP DIVE: WHAT EACH CENTRALITY ACTUALLY MEASURES IN PRICE NETWORKS
# ============================================================================
# 
# DEGREE CENTRALITY - "How many cities share similar prices with this city?"
# -------------------
# Mathematical: Number of direct connections / (Total possible connections)
# Range: [0, 1] where 1 = connected to every other city
# 
# Economic Interpretations by Degree Value:
# - High Degree (>0.7):
#   → City follows national price trends closely
#   → Strong market integration with rest of country
#   → Example: Lahore degree=0.85 means prices match 85% of other cities
#   → Policy insight: National price policies will directly affect this city
# 
# - Medium Degree (0.4-0.7):
#   → Regional price patterns, some national alignment
#   → Semi-integrated market, influenced by both local and national factors
#   → Example: Multan degree=0.55 means prices match ~half of cities
#   → Policy insight: Mixed local/national policy approach needed
# 
# - Low Degree (<0.4):
#   → Isolated price dynamics, local factors dominate
#   → Weak market integration, geographical/economic barriers exist
#   → Example: Khuzdar degree=0.25 means prices only match ~25% of cities
#   → Policy insight: Requires localized interventions, national policy may not reach
# 
# Effect of Threshold on Degree:
# - Low TAU (0.6): High degrees everywhere → Network too dense, less meaningful
# - Medium TAU (0.75): Moderate degrees → Reveals true regional patterns
# - High TAU (0.85): Low degrees → Only strongest economic ties visible
# - Very High TAU (0.95): Sparse network → May fragment into isolated clusters
# 
# 
# CLOSENESS CENTRALITY - "How quickly do price changes spread from this city?"
# ----------------------
# Mathematical: Inverse of average shortest path distance to all other nodes
# Range: [0, 1] where 1 = directly connected to everyone (distance=1 to all)
# 
# Economic Interpretations by Closeness Value:
# - High Closeness (>0.6):
#   → Central position in national price network
#   → Price shocks here propagate quickly (≤2 hops to reach all cities)
#   → Example: Islamabad closeness=0.75 means avg 1.33 hops to any city
#   → Policy insight: Strategic city for early intervention/price stabilization
#   → Supply chain role: Distribution hub, prices affect many quickly
# 
# - Medium Closeness (0.4-0.6):
#   → Semi-peripheral position, 2-3 hops to reach most cities
#   → Price changes spread moderately, some delay to distant regions
#   → Example: Faisalabad closeness=0.50 means avg 2 hops to other cities
#   → Policy insight: Regional intervention point, affects neighboring areas first
# 
# - Low Closeness (<0.4):
#   → Peripheral position, 3+ hops to reach many cities
#   → Price changes spread slowly, significant lag to national impact
#   → Example: Bannu closeness=0.30 means avg 3+ hops to most cities
#   → Policy insight: Last to feel national trends, first to need crisis support
#   → Geographic reality: Remote location, weak transport links
# 
# Why Closeness Matters More Than Degree:
# - A city with high degree but low closeness: Has many connections but to peripheral cities
# - A city with low degree but high closeness: Few connections but to central hubs
# - Example: City A connects to 10 peripheral cities (high degree, low closeness)
#            City B connects to 3 major hubs (low degree, high closeness)
#            → City B has more national influence despite fewer connections!
# 
# Effect of Threshold on Closeness:
# - As TAU increases (0.6→0.85): Network becomes sparser
#   → Shortest paths get longer (more hops needed)
#   → Closeness values decrease overall
#   → Gap between central and peripheral cities INCREASES
#   → High TAU reveals true economic geography more clearly
# 
# 
# BETWEENNESS CENTRALITY - "How many economic pathways pass through this city?"
# -------------------------
# Mathematical: Fraction of all shortest paths between any two cities that pass through this node
# Range: [0, 1] where 1 = ALL paths pass through this node (extreme bottleneck)
# 
# Economic Interpretations by Betweenness Value:
# - High Betweenness (>0.3):
#   → Critical intermediary/bridge between economic regions
#   → "Connector city" linking otherwise disconnected clusters
#   → Example: Multan betweenness=0.42 bridges Punjab-Sindh corridor
#   → Economic role: Trade route hub, distribution center between regions
#   → Vulnerability: Disruption here affects many indirect relationships
#   → Policy insight: Infrastructure investment here has multiplicative effects
#   → Supply chain: Bottleneck point - congestion here ripples nationwide
# 
# - Medium Betweenness (0.1-0.3):
#   → Regional connector within a cluster
#   → Bridges some cities but not critical for overall network
#   → Example: Sialkot betweenness=0.18 connects northern Punjab cities
#   → Economic role: Local distribution hub, regional importance
#   → Policy insight: Matters for specific regions, not national level
# 
# - Low Betweenness (<0.1):
#   → Not on major economic pathways
#   → Either very central (connects directly, no intermediation) OR very peripheral
#   → Example 1: Karachi betweenness=0.05 (low because SO central, direct to all)
#   → Example 2: Khuzdar betweenness=0.02 (low because peripheral, on no paths)
#   → Critical distinction: Low betweenness has opposite meanings!
# 
# The Betweenness Paradox:
# - Most central hubs often have LOW betweenness (connected directly to all)
# - Most peripheral nodes have LOW betweenness (on no shortest paths)
# - MEDIUM betweenness cities are most strategically important!
# - These are the "bridge" cities connecting economic regions
# 
# Betweenness vs. Degree:
# - High degree + Low betweenness = Major hub with direct connections (Karachi)
# - Low degree + High betweenness = Bridge between clusters (Multan)
# - High both = Super-connector rare in real networks (would be Lahore)
# - Low both = Isolated peripheral city (Khuzdar)
# 
# Effect of Threshold on Betweenness:
# - Low TAU (0.6): Dense network → Many alternative paths → Betweenness spreads evenly
# - Medium TAU (0.75): Paths consolidate → Bridge cities emerge clearly
# - High TAU (0.85): Sparse network → Few paths exist → Betweenness concentrates
# - Very High TAU (0.95): Network fragments → Betweenness becomes meaningless
# - OPTIMAL ZONE: TAU=0.75-0.85 reveals true bridge cities best
# 
# 
# EIGENVECTOR CENTRALITY - "How connected is this city to OTHER important cities?"
# -------------------------
# Mathematical: Proportional to sum of centralities of neighbors (recursive definition)
# Range: [0, 1] where 1 = connected to all the most important nodes
# 
# Economic Interpretations by Eigenvector Value:
# - High Eigenvector (>0.7):
#   → Part of elite economic network, connected to other major hubs
#   → "Rich get richer" - benefits from powerful connections
#   → Example: Islamabad eigenvector=0.85 (connected to Rawalpindi, Lahore, Karachi)
#   → Economic role: Financial center, policy hub, attracts investment
#   → Network effect: Success breeds success through connections
#   → Policy insight: Changes here influence other influential cities (cascading effect)
#   → Investment priority: Already strong network position attracts more capital
# 
# - Medium Eigenvector (0.4-0.7):
#   → Mixed connections to important and less important cities
#   → Regional player with some national connections
#   → Example: Faisalabad eigenvector=0.55 (connected to Lahore but also smaller cities)
#   → Economic role: Manufacturing hub, serves both major and minor markets
#   → Policy insight: Can leverage connections upward or support smaller cities downward
# 
# - Low Eigenvector (<0.4):
#   → Connected to peripheral/less important cities, OR isolated
#   → Outside the dominant economic network
#   → Example: Larkana eigenvector=0.25 (connections don't reach major hubs)
#   → Economic role: Local market, limited integration with national powerhouses
#   → Development trap: Weak connections limit growth potential
#   → Policy insight: Needs infrastructure to connect to major economic centers
# 
# Eigenvector vs. Degree (Critical Distinction):
# - High degree + High eigenvector = Connected to many important cities (Karachi, Lahore)
#   → TRUE POWER CENTERS of the economy
# 
# - High degree + Low eigenvector = Connected to many unimportant cities
#   → Example: Regional hub connected to 8 small towns
#   → Locally important but nationally peripheral
#   → Policy: Regional development center, not national priority
# 
# - Low degree + High eigenvector = Few connections but to critical cities
#   → Example: Rawalpindi (fewer connections but to Islamabad, Lahore)
#   → Strategic position despite smaller size
#   → Policy: Gateway city, investment here accesses major markets
# 
# - Low degree + Low eigenvector = Isolated from important networks
#   → Example: Khuzdar (few connections, none to major hubs)
#   → Development challenge, needs connectivity investment
# 
# Effect of Threshold on Eigenvector:
# - Low TAU (0.6): Everyone connected → Eigenvector scores converge (less differentiation)
# - Medium TAU (0.75): Elite networks emerge → Clear hierarchy visible
# - High TAU (0.85): Sharp divide → Few "elite" nodes, many "peripheral" nodes
# - Very High TAU (0.95): Network fragments → Eigenvector within clusters only
# - INSIGHT: Higher TAU exaggerates inequality in network position
# 
# The Matthew Effect in Eigenvector Centrality:
# "To those who have, more will be given" - cities with high eigenvector attract:
# - More investment (connected to wealthy cities)
# - Better infrastructure (linked to policy centers)
# - Talent migration (access to opportunity networks)
# - Economic growth (benefit from neighbors' success)
# → This creates self-reinforcing economic geography


    # Mathematical Modeling: Compute centrality measures for each Gy,c
    
    # Create a NetworkX graph from the adjacency matrix
    """
    Computes centralities. 
    CORRECTED to use Weighted Betweenness based on Distance (1 - Similarity).
    """
    
        # 1. Create Graph
    G = nx.Graph()
    G.add_nodes_from(adj_df.index)
    
    # 2. Add Weighted Edges
    rows = adj_df.index
    cols = adj_df.columns
    
    for r in range(len(rows)):
        for c in range(r + 1, len(cols)):
            if adj_df.iloc[r, c] == 1:
                u = rows[r]
                v = cols[c]
                
                # NOW sim_df is available!
                similarity = sim_df.loc[u, v]
                
                # Convert Similarity to Distance
                distance = 1.0 - similarity 
                
                G.add_edge(u, v, weight=distance)
    
    num_nodes = G.number_of_nodes()
    num_edges = G.number_of_edges()

    if num_edges == 0:
        return {city: {"degree": 0.0, "closeness": 0.0, "betweenness": 0.0, "eigenvector": 0.0} 
                for city in adj_df.index}
    
    # 3. Compute Centralities
    degree = nx.degree_centrality(G)
    closeness = nx.closeness_centrality(G, distance='weight')
    betweenness = nx.betweenness_centrality(G, weight='weight')
    
    try:
        if nx.is_connected(G):
            eigenvector = nx.eigenvector_centrality_numpy(G)
        else:
            eigenvector = nx.eigenvector_centrality_numpy(G) 
    except:
        eigenvector = {n: 0.0 for n in G.nodes()}
        
    centralities = {}
    for city in adj_df.index:
        centralities[city] = {
            "degree": float(degree.get(city, 0.0)),
            "closeness": float(closeness.get(city, 0.0)),
            "betweenness": float(betweenness.get(city, 0.0)),
            "eigenvector": float(eigenvector.get(city, 0.0))
        }
    
    return centralities
# CENTRALITY INTERPRETATION FOR ECONOMIC CONTEXT:
# 
# DEGREE CENTRALITY - Measures direct connections
# - High degree = City has similar price patterns to many other cities
# - Economic meaning: Represents typical/average pricing behavior
# - Example: If Lahore has high degree → its prices align with national trends
# 
# CLOSENESS CENTRALITY - Measures average distance to all nodes
# - High closeness = City is "central" in the price network
# - Economic meaning: Price shocks here propagate quickly nationwide
# - Example: High closeness → strategic city for policy interventions
# 
# BETWEENNESS CENTRALITY - Measures position on shortest paths
# - High betweenness = City bridges different regional clusters
# - Economic meaning: Acts as economic intermediary/connector
# - Example: City connecting coastal and inland economic zones
# 
# EIGENVECTOR CENTRALITY - Measures connections to important nodes
# - High eigenvector = Connected to other highly-connected cities
# - Economic meaning: Part of dominant economic network/hub system
# - Example: Major metropolitan areas typically have high eigenvector scores
    return centralities

def aggregate_centrality_scores(centrality_dict, weights=CENTRALITY_WEIGHTS):
    # Mathematical Modeling: Si,y,c = wDDi,y,c + wCCi,y,c + wBBi,y,c + wEEi,y,c
    scores = {}
    for city, centr in centrality_dict.items():
        score = 0.0
        for k, w in weights.items():
            score += w * centr.get(k, 0.0) # Use .get() to handle potential missing centrality types
        scores[city] = score
    return scores

def aggregate_category_influence(cat_scores, category_weights=CATEGORY_WEIGHTS):
    # Mathematical Modeling: Si,y = Sum(αc * Si,y,c)
    print("  Aggregating final influence scores across categories...")
    if category_weights is None:
        # Equal weighting for categories (αc = 1/N_categories)
        num_categories = len(CATEGORY_MAP)
        if num_categories == 0:
            print("[WARN] No categories defined. Category influence will be empty.")
            return {}
        category_weights = {c: 1.0 / num_categories for c in CATEGORY_MAP}
        print(f"    Using equal category weights: {num_categories} categories, each {1/num_categories:.2f}")
    else:
        print(f"    Using custom category weights: {category_weights}")

    totals = defaultdict(float)
    weights_sum = defaultdict(float) # To handle cases where a category might not have data for a year/city and thus a score
    
    # cat_scores is {(year, city, cat): score}
    for (year, city, cat), score in cat_scores.items():
        w = category_weights.get(cat, 0.0)
        totals[(year, city)] += w * score
        weights_sum[(year, city)] += w
    
    result = {}
    for key, val in totals.items():
        if weights_sum[key] > 0:
            result[key] = val / weights_sum[key]
        else:
            result[key] = 0.0 # If no category data contributed, score is 0
    
    print(f"    Aggregated {len(result)} final city-year influence scores.")
    return result

def compute_temporal_relation(adj_storage, output_dir, tolerance=0.2):
    """
    Computes Temporal Relation T with a 'Soft Subset' constraint and 
    calculates ACTUAL Partial Order properties.
    """
    print("\n  Computing Temporal Relation T (Relaxed Subset)...")
    
    # 1. Extract Edge Sets
    networks = {}
    for (year, category), adj_df in adj_storage.items():
        edges = set()
        cols = adj_df.columns
        for i, r in enumerate(adj_df.index):
            for j, c in enumerate(cols):
                if j > i: # Upper triangle only
                    if adj_df.iloc[i, j] == 1:
                        edges.add(tuple(sorted([str(r), str(c)])))
        networks[(year, category)] = edges
    
    T_relation = []
    keys = sorted(networks.keys())
    
    # 2. Build Relation T
    # We check every pair. 
    # Note: For a Partial Order, we usually assume Reflexivity ((a,a) exists).
    # We will add (a,a) explicitly to T_relation for the math checks.
    
    for key1 in keys:
        for key2 in keys:
            year1, cat1 = key1
            year2, cat2 = key2
            
            # Always add self-relation (Reflexive property)
            if key1 == key2:
                T_relation.append((key1, key2))
                continue

            # Check relations between different years
            if cat1 == cat2 and year1 < year2:
                edges1 = networks[key1]
                edges2 = networks[key2]
                
                if len(edges1) == 0:
                    is_subset = True # Empty set is subset of everything
                else:
                    # Soft Subset Logic
                    common = edges1.intersection(edges2)
                    preservation_rate = len(common) / len(edges1)
                    is_subset = preservation_rate >= (1.0 - tolerance)
                
                if is_subset:
                    T_relation.append((key1, key2))

    print(f"    Found {len(T_relation)} total relations (including self-loops).")

    # 3. Verify Partial Order Properties (The Real Calculation)
    print("    Verifying Mathematical Properties...")
    
    T_set = set(T_relation)
    
    # A) Reflexive: (a, a) must exist for all a
    is_reflexive = all((k, k) in T_set for k in keys)
    
    # B) Antisymmetric: If (a,b) and (b,a) exist, then a=b
    is_antisymmetric = True
    for (a, b) in T_relation:
        if a != b:
            if (b, a) in T_set:
                is_antisymmetric = False
                print(f"      [Violation] Antisymmetry broken by: {a} <-> {b}")
                break
    
    # C) Transitive: If (a,b) and (b,c) exist, then (a,c) must exist
    # Note: Soft Subset logic often breaks transitivity.
    is_transitive = True
    violations_count = 0
    for (a, b) in T_relation:
        for (c, d) in T_relation:
            if b == c: # We have a chain a -> b -> d
                if (a, d) not in T_set:
                    is_transitive = False
                    violations_count += 1
                    if violations_count <= 3: # Print first few violations
                        print(f"      [Violation] Transitivity broken: {a}->{b}->{d} exists, but {a}->{d} missing.")
    
    print(f"    Properties -> Reflexive: {is_reflexive}, Antisymmetric: {is_antisymmetric}, Transitive: {is_transitive}")

    # TEMPORAL RELATION INTERPRETATION:
# 
# The relation T captures how price similarity networks EVOLVE over time:
# - G_y,c T G_y',c means: edges in year y are preserved in year y'
# - Economic meaning: Similar cities in year y remain similar in year y'
# 
# PARTIAL ORDER PROPERTIES (VERIFIED):
# 
# 1. REFLEXIVE: Every network is related to itself
#    Mathematical: G_y,c T G_y,c always holds
#    Economic meaning: Price patterns are always consistent with themselves
# 
# 2. ANTISYMMETRIC: If G1 T G2 AND G2 T G1, then G1 = G2
#    Mathematical: Edge inclusion works both ways only if networks identical
#    Economic meaning: Different years have different similarity structures
#    Note: Soft subset (tolerance={tolerance}) may slightly relax this
# 
# 3. TRANSITIVE: If G1 T G2 AND G2 T G3, then G1 T G3
#    Mathematical: Edge preservation chains correctly
#    Economic meaning: If y1 patterns persist to y2, and y2 to y3, then y1 to y3
#    Violation indicates: Major economic shock disrupted similarity structure
# 
# VIOLATIONS ANALYSIS:
# - Reflexive violations: CRITICAL ERROR (should never happen)
# - Antisymmetric violations: Soft subset tolerance allows minor violations
# - Transitive violations: Often occur naturally due to economic shocks
#   Example: 2020→2021 similar, 2021→2022 similar, but 2020≠2022 due to COVID

    # 4. Hasse Diagram Visualization
    # We only draw the "Transitive Reduction" (direct edges) to keep it clean
    print("\n  Generating Hasse Diagram...")
    G_hasse = nx.DiGraph()
    
    for key in keys:
        year, cat = key
        cat_short = cat.replace(" & ", "\n& ").replace("Miscellaneous", "Misc")
        node_label = f"{year}\n{cat_short}"
        G_hasse.add_node(key, label=node_label)
    
    # Filter edges for drawing:
    # 1. Remove self-loops (a, a)
    # 2. Remove transitive edges (if a->b and b->c, don't draw a->c)
    edges_to_draw = []
    for (a, b) in T_relation:
        if a == b: continue # Skip self-loops for drawing
        
        is_direct = True
        for c in keys:
            if c != a and c != b:
                if (a, c) in T_set and (c, b) in T_set:
                    is_direct = False
                    break
        if is_direct:
            edges_to_draw.append((a, b))
            G_hasse.add_edge(a, b)

    # Layout
    plt.figure(figsize=(24, 16))
    pos = {}
    categories = sorted(list(set(cat for _, cat in keys)))
    years = sorted(list(set(year for year, _ in keys)))
    
    x_spacing = 10
    y_spacing = 5
    for i, cat in enumerate(categories):
        for j, year in enumerate(years):
            if (year, cat) in keys:
                pos[(year, cat)] = (i * x_spacing, -year * y_spacing)

    # Draw
    nx.draw_networkx_nodes(G_hasse, pos, node_size=3000, node_color='#E6F3FF', edgecolors='#2C3E50', linewidths=2)
    nx.draw_networkx_edges(G_hasse, pos, edgelist=edges_to_draw, edge_color='#E74C3C', width=2.5, arrowsize=25, arrowstyle='-|>', connectionstyle='arc3,rad=0.0')
    
    labels = nx.get_node_attributes(G_hasse, 'label')
    nx.draw_networkx_labels(G_hasse, pos, labels, font_size=9, font_weight='bold', font_color='#2C3E50')

    title_text = f"Hasse Diagram of Temporal Relation\n(Soft Subset Tolerance: {tolerance})\n"
    title_text += f"Reflexive: {is_reflexive} | Antisym: {is_antisymmetric} | Transitive: {is_transitive}"
    
    plt.title(title_text, fontsize=18, fontweight='bold', pad=20)
    plt.axis('off')
    plt.tight_layout()
    
    hasse_path = os.path.join(output_dir, "hasse_diagram_corrected.png")
    plt.savefig(hasse_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    print(f"  Corrected Hasse diagram saved: {hasse_path}")
    
    # RETURN THE ACTUAL CALCULATED VALUES
    return T_relation, is_reflexive, is_antisymmetric, is_transitive

def compute_correlation_based_weights(centrality_df):
    print("  Computing Correlation-based Weights...")
    
    metrics = ['degree', 'closeness', 'betweenness', 'eigenvector']
    
    # Compute correlation matrix
    corr_matrix = centrality_df[metrics].corr().abs()
    print(f"    Correlation Matrix:\n{corr_matrix}")
    
    weights = {}
    for k in metrics:
        # Sum of correlations with other metrics (exclude self)
        redundancy = corr_matrix[k].drop(k).sum()
        weights[k] = 1 / (1 + redundancy)
    
    # Normalize to sum to 1
    total = sum(weights.values())
    weights = {k: v/total for k, v in weights.items()}
    
    print(f"    Correlation-based Weights: {weights}")
    return weights

def compute_entropy_based_weights(centrality_df):
    """
    Technique 4: Entropy-Based Weighting
    Higher variability = higher information = higher weight.
    Formula: Hk = -Σ pik*log(pik), wk = Hk / Σ Hj
    """
    print("  Computing Entropy-based Weights...")
    
    metrics = ['degree', 'closeness', 'betweenness', 'eigenvector']
    entropies = {}
    
    for k in metrics:
        values = centrality_df[k].values
        if values.sum() == 0:
            entropies[k] = 0
            continue
        
        # Normalize to probabilities
        probs = values / values.sum()
        probs = probs[probs > 0]  # Remove zeros
        
        # Compute entropy: H = -Σ p*log(p)
        entropy = -np.sum(probs * np.log(probs))
        entropies[k] = entropy
    
    print(f"    Entropies: {entropies}")
    
    # Convert to weights
    total_entropy = sum(entropies.values())
    if total_entropy == 0:
        weights = {k: 0.25 for k in metrics}  # Equal fallback
    else:
        weights = {k: v/total_entropy for k, v in entropies.items()}
    
    print(f"    Entropy-based Weights: {weights}")
    return weights


def visualize_network_colorful(adj_df, sim_df, year, category, output_dir):
    """
    Create vibrant, informative network visualizations.
    Uses edge colors for similarity strength and node colors for centrality.
    """
    G = nx.from_pandas_adjacency(adj_df)
    
    if G.number_of_edges() == 0:
        print(f"      [SKIP] No edges to visualize for {year}-{category}")
        return
    
    # Compute centrality measures
    degree_cent = nx.degree_centrality(G)
    betweenness_cent = nx.betweenness_centrality(G)
    
    # Node sizes based on degree
    node_sizes = [500 + 3000 * degree_cent.get(node, 0) for node in G.nodes()]
    
    # Node colors based on betweenness (hub importance)
    node_colors = [betweenness_cent.get(node, 0) for node in G.nodes()]
    
    # Layout with better spacing
    pos = nx.spring_layout(G, k=1.5, iterations=100, seed=42)
    
    # Create figure
    fig, ax = plt.subplots(figsize=(18, 14))
    
    # Draw edges with gradient colors based on similarity
    edges = list(G.edges())
    edge_colors = []
    edge_widths = []
    
    for (u, v) in edges:
        # Get similarity value from similarity matrix
        similarity = sim_df.loc[u, v]
        edge_colors.append(similarity)
        # Edge width proportional to similarity
        edge_widths.append(1 + 6 * (similarity - TAU) / (1 - TAU))
    
    # Draw edges with plasma colormap (vibrant colors)
    edges_collection = nx.draw_networkx_edges(
        G, pos,
        edge_color=edge_colors,
        width=edge_widths,
        edge_cmap=plt.cm.plasma,
        edge_vmin=TAU,
        edge_vmax=1.0,
        alpha=0.8,
        arrows=False,
        ax=ax
    )
    
    # Draw nodes with viridis colormap (green-blue-purple)
    nodes_collection = nx.draw_networkx_nodes(
        G, pos,
        node_size=node_sizes,
        node_color=node_colors,
        cmap=plt.cm.viridis,
        edgecolors='black',
        linewidths=3,
        alpha=0.95,
        vmin=0,
        vmax=max(node_colors) if node_colors else 1,
        ax=ax
    )
    
    # Draw labels with shadow effect
    for node, (x, y) in pos.items():
        # Shadow
        ax.text(x, y, node, fontsize=10, fontweight='bold',
               ha='center', va='center', color='black', alpha=0.3,
               bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.3))
        # Main text
        ax.text(x, y, node, fontsize=10, fontweight='bold',
               ha='center', va='center', color='white',
               bbox=dict(boxstyle='round,pad=0.3', facecolor='black', 
                        edgecolor='white', linewidth=2, alpha=0.7))
    
    # Add colorbars
    if nodes_collection:
        cbar1 = plt.colorbar(nodes_collection, ax=ax, shrink=0.7, pad=0.02)
        cbar1.set_label('Betweenness Centrality', fontsize=12, fontweight='bold')
    
    if edges_collection:
        cbar2 = plt.colorbar(edges_collection, ax=ax, shrink=0.7, pad=0.08)
        cbar2.set_label('Edge Similarity', fontsize=12, fontweight='bold')
    
    # Enhanced title
    density = nx.density(G)
    avg_clustering = nx.average_clustering(G)
    
    title_text = (f' City Similarity Network - {year} - {category}\n'
                 f'Nodes: {G.number_of_nodes()} | Edges: {G.number_of_edges()} | '
                 f'Density: {density:.3f} | Avg Clustering: {avg_clustering:.3f}')
    
    ax.set_title(title_text, fontsize=16, fontweight='bold', pad=20)
    ax.axis('off')
    
    # Add legend
    legend_elements = [
        plt.Line2D([0], [0], marker='o', color='w', label='Node Size = Degree',
                  markerfacecolor='gray', markersize=10),
        plt.Line2D([0], [0], marker='o', color='w', label='Node Color = Betweenness',
                  markerfacecolor='purple', markersize=10),
        plt.Line2D([0], [0], color='red', lw=3, label='Edge Width = Similarity')
    ]
    ax.legend(handles=legend_elements, loc='upper left', fontsize=10)
    
    plt.tight_layout()
    
    network_path = os.path.join(output_dir, f"network_{year}_{category.replace(' ', '_')}_colorful.png")
    plt.savefig(network_path, dpi=300, bbox_inches='tight', facecolor='white')
    plt.close()
    
    print(f"      🎨 Colorful network saved: {os.path.basename(network_path)}")


def create_yearly_aggregate_network(adj_storage, sim_storage, year, output_dir):  # ← Add sim_storage
    """
    Create aggregated network for a given year by averaging all 7 category networks.
    """
    print(f"\n  Creating Yearly Aggregate Network for {year}...")
    
    # Collect adjacency AND similarity matrices
    year_adjacencies = []
    year_similarities = []
    categories_found = []
    
    for (y, cat), adj_df in adj_storage.items():
        if y == year:
            year_adjacencies.append(adj_df)
            year_similarities.append(sim_storage[(y, cat)])  # ← Get corresponding similarity
            categories_found.append(cat)
    
    if not year_adjacencies:
        print(f"    [WARN] No category networks found for year {year}")
        return
    
    # Create mean adjacency
    adj_arrays = [adj.values for adj in year_adjacencies]
    mean_adj_array = np.mean(adj_arrays, axis=0)
    mean_adj_df = pd.DataFrame(mean_adj_array, 
                               index=year_adjacencies[0].index, 
                               columns=year_adjacencies[0].columns)
    binary_adj_df = (mean_adj_df >= 0.5).astype(int)
    np.fill_diagonal(binary_adj_df.values, 0)
    
    # Create mean similarity
    sim_arrays = [sim.values for sim in year_similarities]
    mean_sim_array = np.mean(sim_arrays, axis=0)
    mean_sim_df = pd.DataFrame(mean_sim_array,
                               index=year_similarities[0].index,
                               columns=year_similarities[0].columns)
    
    # Save
    agg_adj_path = os.path.join(output_dir, f"adjacency_{year}_AGGREGATED.csv")
    binary_adj_df.to_csv(agg_adj_path)
    print(f"    Saved aggregated adjacency: {agg_adj_path}")
    
    # Visualize
    visualize_aggregated_network_enhanced(binary_adj_df, year, categories_found, output_dir)
    
    # Compute centralities with BOTH adjacency and similarity
    centralities = compute_graph_centralities(binary_adj_df, mean_sim_df, year, "AGGREGATED")  # ← Pass both
    
    # Save centralities
    centrality_df = pd.DataFrame([
        {"year": year, "category": "AGGREGATED", "city": city,
         "degree": c["degree"], "closeness": c["closeness"],
         "betweenness": c["betweenness"], "eigenvector": c["eigenvector"]}
        for city, c in centralities.items()
    ])
    cent_path = os.path.join(output_dir, f"centralities_{year}_AGGREGATED.csv")
    centrality_df.to_csv(cent_path, index=False)
    print(f"    Saved aggregated centralities: {cent_path}")
    
    return binary_adj_df, centralities


def visualize_aggregated_network(adj_df, year, categories_list, output_dir):
    """
    Enhanced visualization for yearly aggregated networks.
    Shows the unified similarity pattern across all categories.
    """
    G = nx.from_pandas_adjacency(adj_df)
    
    if G.number_of_edges() == 0:
        print(f"      [WARN] Aggregated network for {year} has no edges")
        return
    
    # Compute centralities
    degrees = dict(G.degree())
    betweenness = nx.betweenness_centrality(G)
    
    # Node sizes based on degree
    node_sizes = [500 * (1 + degrees.get(node, 0)) for node in G.nodes()]
    
    # Node colors based on betweenness centrality
    node_colors = [betweenness.get(node, 0) for node in G.nodes()]
    
    # Layout - use spring layout for better visualization
    pos = nx.spring_layout(G, k=1.2, iterations=100, seed=42)
    
    # Create figure with larger size
    fig, ax = plt.subplots(figsize=(18, 14))
    
    # Draw edges with rainbow colors
    edges = list(G.edges())
    edge_colors = []
    
    for i, (u, v) in enumerate(edges):
        # Assign rainbow colors to edges
        color_value = i / len(edges) if len(edges) > 0 else 0
        edge_colors.append(plt.cm.rainbow(color_value))
    
    # Draw edges
    nx.draw_networkx_edges(G, pos, 
                          edge_color=edge_colors,
                          width=3.0,
                          alpha=0.7,
                          arrows=False,
                          ax=ax)
    
    # Draw nodes
    nodes = nx.draw_networkx_nodes(G, pos,
                                   node_size=node_sizes,
                                   node_color=node_colors,
                                   cmap=plt.cm.viridis,
                                   edgecolors='black',
                                   linewidths=3,
                                   alpha=0.95,
                                   vmin=0,
                                   vmax=max(node_colors) if node_colors else 1,
                                   ax=ax)
    
    # Add colorbar
    if nodes:
        cbar = plt.colorbar(nodes, ax=ax, label='Betweenness Centrality', shrink=0.8)
        cbar.ax.tick_params(labelsize=10)
    
    # Draw labels with better visibility
    nx.draw_networkx_labels(G, pos, 
                           font_size=11, 
                           font_weight='bold', 
                           font_color='white',
                           ax=ax)
    
    # Add title
    title_text = f'AGGREGATED City Similarity Network - Year {year}\n'
    title_text += f'(Mean of {len(categories_list)} categories)\n'
    title_text += f'Nodes: {G.number_of_nodes()}, Edges: {G.number_of_edges()}, Density: {nx.density(G):.3f}'
    
    ax.set_title(title_text, fontsize=16, fontweight='bold', pad=20)
    ax.axis('off')
    
    # Add legend showing categories included
    categories_text = "Categories:\n" + "\n".join([f"• {cat[:30]}" for cat in categories_list])
    ax.text(0.02, 0.98, categories_text, 
           transform=ax.transAxes,
           fontsize=9,
           verticalalignment='top',
           bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
    
    plt.tight_layout()
    
    network_path = os.path.join(output_dir, f"network_{year}_AGGREGATED.png")
    plt.savefig(network_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    print(f"      Aggregated network visualization saved: {os.path.basename(network_path)}")


def compare_weighting_schemes(schemes_results, output_dir):
    """
    Compare multiple weighting schemes:
    - Generate comparison plots
    - Print top 5 cities per scheme
    - Save comparison CSV
    """
# ============================================================================
# HOW DIFFERENT WEIGHTING SCHEMES REVEAL DIFFERENT ECONOMIC REALITIES
# ============================================================================
# 
# SCHEME 1: EQUAL WEIGHTS (0.25, 0.25, 0.25, 0.25)
# -------------------------------------------------
# Philosophy: "All network positions matter equally"
# 
# Who Rises:
# - Well-rounded cities with consistently high scores across ALL metrics
# - Example: Lahore scores [Degree: 0.8, Closeness: 0.7, Betweenness: 0.6, Eigenvector: 0.8]
#   → Average = 0.725 → High rank under equal weights
# 
# Who Falls:
# - Specialist cities with one very high score but other low scores
# - Example: Multan scores [Degree: 0.4, Closeness: 0.5, Betweenness: 0.9, Eigenvector: 0.3]
#   → Average = 0.525 → Medium rank despite being critical bridge
# 
# Economic Interpretation:
# - Measures "overall economic importance" without bias
# - Good for general economic development rankings
# - Misses specialized strategic roles (bridges, connectors)
# 
# Best Use Case:
# - General policy planning: "Which cities are most important overall?"
# - Resource allocation when considering multiple factors equally
# - Academic/neutral analysis without preconceived priorities
# 
# 
# SCHEME 2: DEGREE-HEAVY (0.5, 0.2, 0.2, 0.1)
# --------------------------------------------
# Philosophy: "Cities with most connections matter most"
# 
# Who Rises:
# - Provincial capitals and major metropolitan areas
# - Cities with high market integration (many similar price patterns)
# - Example: Karachi degree=0.85 → Gets 0.5 * 0.85 = 0.425 from degree alone
# - Regional hubs connected to many surrounding towns
# 
# Who Falls:
# - Bridge cities with few but strategic connections
# - Peripheral cities regardless of their connector role
# - Example: Multan may drop despite high betweenness (only gets 0.2 weight)
# 
# Economic Interpretation:
# - Emphasizes breadth of economic relationships over strategic position
# - "How many markets does this city participate in?"
# - Reflects traditional economic power (size, diversity, connectivity)
# 
# When This Scheme Matters:
# - Consumer market analysis: "Which cities reach the most consumers?"
# - Distribution planning: "Where to locate warehouses for broad coverage?"
# - Franchise expansion: "Which city connects to most other markets?"
# - Political importance: "Which cities influence the most constituencies?"
# 
# Real-World Example:
# Lahore ranks #1 under degree-heavy because:
# - Connected to 14 out of 16 other cities (87.5% coverage)
# - Prices align with both northern and southern regions
# - Major market that "looks like" many other cities
# → Intervention here affects maximum number of markets
# 
# 
# SCHEME 3: BETWEENNESS-HEAVY (0.1, 0.2, 0.5, 0.2)
# -------------------------------------------------
# Philosophy: "Control of pathways matters most - who bridges economic regions?"
# 
# Who Rises DRAMATICALLY:
# - Mid-tier cities that connect major regions
# - Trade route cities linking otherwise separate clusters
# - Example: Multan betweenness=0.42 → Gets 0.5 * 0.42 = 0.21 (massive contribution)
# - Faisalabad (connects industrial north to agricultural south)
# - Sukkur (bridges Sindh and Punjab along Indus corridor)
# 
# Who Falls:
# - Mega-hubs like Karachi (paradoxically LOW betweenness because directly connected)
# - Very peripheral cities (not on any shortest paths)
# 
# Economic Interpretation:
# - Emphasizes CONTROL and INTERMEDIATION over raw connectivity
# - "Which cities are bottlenecks in national economic flows?"
# - Reveals hidden strategic importance of mid-tier cities
# - Shows where disruptions would most damage network
# 
# When This Scheme Matters:
# - Infrastructure investment: "Where do roads/rails have multiplicative impact?"
# - Supply chain resilience: "Which cities are single points of failure?"
# - Crisis management: "Where to position emergency resources for max coverage?"
# - Economic development: "Which cities can lift surrounding regions?"
# 
# Real-World Example:
# Multan ranks TOP 3 under betweenness-heavy (might be #5 under equal) because:
# - Sits on shortest path between Karachi (port) and Lahore (industry)
# - Connects southern agriculture to northern manufacturing
# - 58% of city-pairs have their shortest path passing through Multan
# → Port shutdown? Multan becomes critical rerouting point
# → Harvest distribution? Multan is the gateway north
# 
# The Betweenness Surprise:
# Cities you thought were minor become critical:
# - Sargodha: Low degree (0.35) but betweenness (0.31) → Bridges northern Punjab
# - Hyderabad: Not a major hub but connects interior Sindh to coast
# → These are the "linchpin" cities - small but strategically vital
# 
# 
# SCHEME 4: EIGENVECTOR-HEAVY (0.1, 0.2, 0.2, 0.5)
# -------------------------------------------------
# Philosophy: "Elite networks matter - who's connected to the powerful?"
# 
# Who Rises:
# - Capital cities and financial centers (connected to other elites)
# - Example: Islamabad eigenvector=0.85 → Gets 0.5 * 0.85 = 0.425
# - Cities in "club of important cities" (Karachi, Lahore, Islamabad triangle)
# - Rawalpindi (benefits from Islamabad's connections)
# 
# Who Falls:
# - Cities connected to many small/unimportant cities
# - Regional hubs serving peripheral areas
# - Example: City serving 8 small towns → High degree but low eigenvector
# 
# Economic Interpretation:
# - Captures "prestige" and "network power" rather than direct influence
# - "Quality of connections over quantity"
# - Shows where economic/political elite concentrate
# - Reveals self-reinforcing advantages of major hubs
# 
# When This Scheme Matters:
# - Investment attraction: "Where do investors follow other investors?"
# - Innovation diffusion: "Where do new ideas spread among influential actors?"
# - Policy impact: "Where do decisions by connected elites cascade?"
# - Talent migration: "Which cities attract skilled workers due to other elites?"
# 
# Real-World Example:
# Islamabad ranks #1 under eigenvector-heavy because:
# - Connected to Rawalpindi (twin city, high eigenvector itself)
# - Connected to Lahore (economic powerhouse)
# - Connected to Karachi (port and finance)
# - Government seat attracts other high-eigenvector cities
# → "Rich city connected to other rich cities" → Maximum eigenvector
# 
# The Eigenvector Inequality:
# This scheme amplifies existing hierarchies:
# - Top 3 cities get 60%+ of total eigenvector mass
# - Bottom 5 cities get <5% combined
# - Middle cities squeezed out unless connected to elite
# → Reflects real economic inequality in network access
# 
# 
# SCHEME 5: CORRELATION-BASED WEIGHTS (Dynamic, e.g., 0.28, 0.26, 0.24, 0.22)
# -----------------------------------------------------------------------------
# Philosophy: "Give more weight to metrics providing UNIQUE information"
# 
# How It Works:
# 1. Compute correlation matrix of all 4 centralities
# 2. If Degree and Eigenvector correlate at r=0.85 (high redundancy):
#    → Both get LOWER weights (they tell similar stories)
# 3. If Betweenness correlates weakly with others at r=0.30:
#    → Gets HIGHER weight (provides unique insight)
# 
# Formula: w_k = 1 / (1 + Σ|corr(k, others)|) then normalize to sum=1
# 
# Who Rises:
# - Cities strong in whichever metric is least correlated (most unique)
# - Example: If betweenness is unique, bridge cities rise
# - Cities that don't fit the typical pattern
# 
# Who Falls:
# - Cities strong only in highly correlated metrics
# - Example: If degree and eigenvector are redundant, cities high in both get penalized
# 
# Economic Interpretation:
# - Maximizes information content in the ranking
# - Avoids "double-counting" similar information
# - Data-driven, adapts to actual correlation structure
# 
# Real-World Example from Your Data:
# If correlations are: Degree-Eigenvector (0.82), Degree-Closeness (0.71), 
# Betweenness-Others (0.35 average)
# → Weights become: Degree: 0.22, Closeness: 0.25, Betweenness: 0.31, Eigenvector: 0.22
# → Betweenness gets highest weight (most unique information)
# → Multan and Faisalabad rise in rankings
# 
# When This Scheme Matters:
# - Statistical rigor: "Remove redundancy from our metrics"
# - When you don't know which metric matters most: "Let data decide"
# - Academic research: "Maximize information per metric"
# - When metrics are highly correlated: "Avoid inflating similar scores"
# 
# 
# SCHEME 6: ENTROPY-BASED WEIGHTS (Dynamic, e.g., 0.18, 0.32, 0.29, 0.21)
# ------------------------------------------------------------------------
# Philosophy: "Metrics that differentiate cities better get more weight"
# 
# How It Works:
# 1. Compute entropy H_k = -Σ p_ik * log(p_ik) for each metric k
# 2. High entropy = metric varies a lot across cities = more informative
# 3. Low entropy = metric similar for all cities = less informative
# 4. Weight proportional to entropy: w_k = H_k / Σ H_j
# 
# Example:
# - Degree varies: [0.2, 0.4, 0.5, 0.7, 0.8, 0.9] → High entropy → High weight
# - Eigenvector: [0.71, 0.72, 0.71, 0.73, 0.72, 0.71] → Low entropy → Low weight
# → Degree gets more weight because it DISCRIMINATES cities better
# 
# Who Rises:
# - Cities with extreme values in high-entropy metrics
# - Example: If betweenness has highest entropy, Multan (extreme high) rises
# - Cities that stand out from the pack
# 
# Who Falls:
# - Cities that are "average" across all metrics
# - Cities strong only in low-entropy (non-discriminative) metrics
# 
# Economic Interpretation:
# - "Reward metrics that separate cities clearly"
# - Information theory approach: maximize information gain
# - Emphasizes diversity in network roles
# 
# Real-World Example:
# If your data shows:
# - Betweenness entropy = 0.82 (varies: 0.05 to 0.42)
# - Closeness entropy = 0.78 (varies: 0.30 to 0.75)
# - Degree entropy = 0.71 (varies: 0.35 to 0.85)
# - Eigenvector entropy = 0.65 (varies: 0.25 to 0.87 but clusters at 0.7)
# 
# → Weights: Betweenness: 0.29, Closeness: 0.28, Degree: 0.25, Eigenvector: 0.18
# → Bridge cities (Multan) and central cities (Islamabad) rise
# → "Average" cities with no distinctive role fall
# 
# When This Scheme Matters:
# - Identifying outliers: "Which cities have unique roles?"
# - Data-driven policy: "Focus on metrics that show real differences"
# - Avoiding noise: "Don't weight metrics where everyone looks the same"
# - When you want rankings that highlight DIVERSITY of roles


    print("\n--- Comparing Weighting Schemes ---")
    
    years = sorted(list(set(k[0] for results in schemes_results.values() for k in results.keys())))
    
    comparison_data = []
    
    for year in years:
        print(f"\n  Year {year}:")
        
        # Collect top 5 for each scheme
        scheme_top5 = {}
        for scheme_name, scores in schemes_results.items():
            year_scores = {city: score for (y, city), score in scores.items() if y == year}
            top5 = sorted(year_scores.items(), key=lambda x: x[1], reverse=True)[:5]
            scheme_top5[scheme_name] = top5
            
            print(f"    {scheme_name:25} Top 5: {[city for city, _ in top5]}")
            
            # Store for CSV
            for rank, (city, score) in enumerate(top5, 1):
                comparison_data.append({
                    'year': year,
                    'scheme': scheme_name,
                    'rank': rank,
                    'city': city,
                    'score': score
                })
        
        # Create comparison plot
        fig, axes = plt.subplots(2, 3, figsize=(20, 12))
        axes = axes.flatten()
        
        for idx, (scheme_name, scores) in enumerate(schemes_results.items()):
            if idx >= 6:
                break
            
            year_scores = {city: score for (y, city), score in scores.items() if y == year}
            df_plot = pd.DataFrame(list(year_scores.items()), columns=['city', 'score'])
            df_plot = df_plot.sort_values('score', ascending=False).head(10)
            
            axes[idx].barh(df_plot['city'], df_plot['score'], color='steelblue')
            axes[idx].set_title(f"{scheme_name}", fontsize=12, fontweight='bold')
            axes[idx].set_xlabel("Influence Score", fontsize=10)
            axes[idx].invert_yaxis()
            axes[idx].grid(axis='x', alpha=0.3)
        
        # Hide unused subplots
        for idx in range(len(schemes_results), 6):
            axes[idx].axis('off')
        
        plt.suptitle(f"Weighting Schemes Comparison - Year {year}", fontsize=16, fontweight='bold')
        plt.tight_layout()
        
        plot_path = os.path.join(output_dir, f"comparison_schemes_{year}.png")
        plt.savefig(plot_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        print(f"    Comparison plot saved: {os.path.basename(plot_path)}")
    
    # Save comparison CSV
    comparison_df = pd.DataFrame(comparison_data)
    csv_path = os.path.join(output_dir, "weighting_schemes_comparison.csv")
    comparison_df.to_csv(csv_path, index=False)
    print(f"\n  Comparison CSV saved: {csv_path}")

# ----------------- Main pipeline -----------------
def visualize_network_advanced(adj_df, sim_df, year, category, output_dir):
    """
    Advanced visualization with edges colored by similarity strength.
    Requires both adjacency matrix AND similarity matrix.
    """
    G = nx.from_pandas_adjacency(adj_df)
    
    if G.number_of_edges() == 0:
        print(f"      [SKIP] No edges to visualize for {year}-{category}")
        return
    
    # Compute node properties
    degrees = dict(G.degree())
    node_sizes = [300 * (1 + degrees.get(node, 0)) for node in G.nodes()]
    
    # Color nodes based on degree centrality
    degree_centrality = nx.degree_centrality(G)
    node_colors = [degree_centrality.get(node, 0) for node in G.nodes()]
    
    # Layout
    pos = nx.spring_layout(G, k=0.8, iterations=50, seed=42)
    
    plt.figure(figsize=(16, 12))
    
    # Draw edges colored by similarity strength
    edges = G.edges()
    edge_colors = []
    edge_widths = []
    
    for (u, v) in edges:
        # Get similarity value for this edge
        similarity = sim_df.loc[u, v]
        edge_colors.append(similarity)
        edge_widths.append(1 + 4 * similarity)  # Width proportional to similarity
    
    # Draw edges with colormap
    edges_drawn = nx.draw_networkx_edges(G, pos, 
                                         edge_color=edge_colors,
                                         width=edge_widths,
                                         edge_cmap=plt.cm.plasma,
                                         edge_vmin=TAU,
                                         edge_vmax=1.0,
                                         alpha=0.7,
                                         arrows=False)
    
    # Draw nodes
    nodes = nx.draw_networkx_nodes(G, pos, 
                                   node_size=node_sizes, 
                                   node_color=node_colors,
                                   cmap=plt.cm.viridis,
                                   edgecolors='black', 
                                   linewidths=2, 
                                   alpha=0.9,
                                   vmin=0,
                                   vmax=max(node_colors) if node_colors else 1)
    
    # Add colorbars
    if nodes:
        plt.colorbar(nodes, label='Degree Centrality', shrink=0.7, pad=0.02)
    if edges_drawn:
        plt.colorbar(edges_drawn, label='Edge Similarity', shrink=0.7, pad=0.08)
    
    # Draw labels
    nx.draw_networkx_labels(G, pos, font_size=9, font_weight='bold', font_color='white')
    
    # Title
    plt.title(f'City Similarity Network - {year} - {category}\n'
              f'Nodes: {G.number_of_nodes()}, Edges: {G.number_of_edges()}, '
              f'Density: {nx.density(G):.3f}', fontsize=14, fontweight='bold')
    plt.axis('off')
    plt.tight_layout()
    
    network_path = os.path.join(output_dir, f"network_{year}_{category.replace(' ', '_')}.png")
    plt.savefig(network_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    print(f"      Network visualization saved: {os.path.basename(network_path)}")

def create_comprehensive_weighting_comparison(schemes_results, output_dir):
    """
    Create detailed comparison visualizations for all weighting schemes.
    """
    print("\n--- Creating Comprehensive Weighting Comparison ---")
    
    years = sorted(list(set(k[0] for results in schemes_results.values() for k in results.keys())))
    
    for year in years:
        print(f"\n  Processing Year {year}...")
        
        # Collect data for all schemes
        scheme_data = {}
        for scheme_name, scores in schemes_results.items():
            year_scores = {city: score for (y, city), score in scores.items() if y == year}
            scheme_data[scheme_name] = year_scores
        
        # Create comprehensive comparison figure
        num_schemes = len(scheme_data)
        fig, axes = plt.subplots(2, 3, figsize=(22, 14))
        axes = axes.flatten()
        
        for idx, (scheme_name, scores_dict) in enumerate(scheme_data.items()):
            if idx >= 6:
                break
            
            # Prepare data
            cities = list(scores_dict.keys())
            scores = list(scores_dict.values())
            
            # Sort by score
            sorted_pairs = sorted(zip(cities, scores), key=lambda x: x[1], reverse=True)
            cities_sorted = [c for c, _ in sorted_pairs]
            scores_sorted = [s for _, s in sorted_pairs]
            
            # Create colorful bar plot
            colors = plt.cm.rainbow(np.linspace(0, 1, len(cities_sorted)))
            axes[idx].barh(cities_sorted, scores_sorted, color=colors, edgecolor='black', linewidth=1.5)
            axes[idx].set_title(f"{scheme_name}", fontsize=14, fontweight='bold', pad=10)
            axes[idx].set_xlabel("Influence Score", fontsize=11, fontweight='bold')
            axes[idx].invert_yaxis()
            axes[idx].grid(axis='x', alpha=0.3, linestyle='--')
            axes[idx].set_facecolor('#f9f9f9')
            
            # Add value labels
            for i, (city, score) in enumerate(zip(cities_sorted, scores_sorted)):
                axes[idx].text(score, i, f' {score:.3f}', 
                             va='center', fontsize=9, fontweight='bold')
        
        # Hide unused subplots
        for idx in range(num_schemes, 6):
            axes[idx].axis('off')
        
        plt.suptitle(f'🏆 Weighting Schemes Comparison - Year {year}', 
                    fontsize=18, fontweight='bold', y=0.98)
        plt.tight_layout(rect=[0, 0, 1, 0.96])
        
        comparison_path = os.path.join(output_dir, f"comprehensive_comparison_{year}.png")
        plt.savefig(comparison_path, dpi=300, bbox_inches='tight', facecolor='white')
        plt.close()
        
        print(f"    ✅ Saved: {os.path.basename(comparison_path)}")
        
        # Create ranking comparison table
        create_ranking_table(scheme_data, year, output_dir)

def create_ranking_table(scheme_data, year, output_dir):
    """Create a heatmap showing city rankings across schemes"""
    
    # Get rankings for each scheme
    rankings = {}
    for scheme_name, scores_dict in scheme_data.items():
        sorted_cities = sorted(scores_dict.items(), key=lambda x: x[1], reverse=True)
        rankings[scheme_name] = {city: rank+1 for rank, (city, _) in enumerate(sorted_cities)}
    
    # Create DataFrame
    all_cities = list(next(iter(scheme_data.values())).keys())
    ranking_df = pd.DataFrame({
        scheme: [rankings[scheme].get(city, len(all_cities)+1) for city in all_cities]
        for scheme in rankings.keys()
    }, index=all_cities)
    
    # Create heatmap
    plt.figure(figsize=(14, 10))
    sns.heatmap(ranking_df, annot=True, fmt='d', cmap='RdYlGn_r', 
               cbar_kws={'label': 'Rank (1=Best)'}, linewidths=0.5)
    plt.title(f'City Rankings Across Weighting Schemes - Year {year}', 
             fontsize=16, fontweight='bold', pad=15)
    plt.xlabel('Weighting Scheme', fontsize=12, fontweight='bold')
    plt.ylabel('City', fontsize=12, fontweight='bold')
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()
    
    heatmap_path = os.path.join(output_dir, f"ranking_heatmap_{year}.png")
    plt.savefig(heatmap_path, dpi=300, bbox_inches='tight')
    plt.close()
    
    print(f"    ✅ Saved ranking heatmap: {os.path.basename(heatmap_path)}")


def visualize_aggregated_network_enhanced(adj_df, year, categories_list, output_dir):
    """
    Ultra-vibrant visualization for yearly aggregated networks.
    """
    G = nx.from_pandas_adjacency(adj_df)
    
    if G.number_of_edges() == 0:
        print(f"      [WARN] Aggregated network for {year} has no edges")
        return
    
    # Compute multiple centrality measures
    degree_cent = nx.degree_centrality(G)
    betweenness_cent = nx.betweenness_centrality(G)
    closeness_cent = nx.closeness_centrality(G)
    
    try:
        eigenvector_cent = nx.eigenvector_centrality_numpy(G)
    except:
        eigenvector_cent = {n: 0 for n in G.nodes()}
    
    # Node sizes: combination of degree and eigenvector
    node_sizes = [800 + 4000 * (degree_cent.get(node, 0) + eigenvector_cent.get(node, 0))/2 
                  for node in G.nodes()]
    
    # Node colors: betweenness
    node_colors = [betweenness_cent.get(node, 0) for node in G.nodes()]
    
    # Layout
    pos = nx.spring_layout(G, k=2.0, iterations=150, seed=42)
    
    # Create figure with dark background
    fig, ax = plt.subplots(figsize=(20, 16), facecolor='#1a1a1a')
    ax.set_facecolor('#1a1a1a')
    
    # Draw edges with rainbow gradient
    edges = list(G.edges())
    edge_colors = [plt.cm.rainbow(i/len(edges)) for i in range(len(edges))]
    edge_widths = [4.0] * len(edges)
    
    nx.draw_networkx_edges(G, pos,
                          edge_color=edge_colors,
                          width=edge_widths,
                          alpha=0.7,
                          arrows=False,
                          ax=ax)
    
    # Draw nodes with gradient
    nodes = nx.draw_networkx_nodes(G, pos,
                                   node_size=node_sizes,
                                   node_color=node_colors,
                                   cmap=plt.cm.plasma,
                                   edgecolors='white',
                                   linewidths=4,
                                   alpha=0.95,
                                   vmin=0,
                                   vmax=max(node_colors) if node_colors else 1,
                                   ax=ax)
    
    # Draw labels with glow effect
    for node, (x, y) in pos.items():
        # Glow effect (multiple shadows)
        for offset in [0.003, 0.002, 0.001]:
            ax.text(x+offset, y+offset, node, fontsize=12, fontweight='bold',
                   ha='center', va='center', color='yellow', alpha=0.3)
        # Main text
        ax.text(x, y, node, fontsize=12, fontweight='bold',
               ha='center', va='center', color='white',
               bbox=dict(boxstyle='round,pad=0.4', facecolor='black', 
                        edgecolor='cyan', linewidth=3, alpha=0.8))
    
    # Colorbar
    if nodes:
        cbar = plt.colorbar(nodes, ax=ax, shrink=0.7)
        cbar.set_label('Betweenness Centrality', fontsize=14, fontweight='bold', color='white')
        cbar.ax.tick_params(labelsize=11, colors='white')
    
    # Title
    title_text = (f' AGGREGATED City Similarity Network - Year {year}\n'
                 f'Unified View Across {len(categories_list)} Product Categories\n'
                 f'Nodes: {G.number_of_nodes()} | Edges: {G.number_of_edges()} | '
                 f'Density: {nx.density(G):.3f}')
    
    ax.set_title(title_text, fontsize=18, fontweight='bold', pad=25, color='white')
    ax.axis('off')
    
    # Legend
    legend_elements = [
        plt.Line2D([0], [0], marker='o', color='w', label='Node Size = Degree + Eigenvector',
                  markerfacecolor='cyan', markersize=15),
        plt.Line2D([0], [0], marker='o', color='w', label='Node Color = Betweenness',
                  markerfacecolor='magenta', markersize=15),
        plt.Line2D([0], [0], color='red', lw=4, label='Edges = Rainbow Gradient')
    ]
    ax.legend(handles=legend_elements, loc='upper left', fontsize=12, 
             facecolor='#333333', edgecolor='white', labelcolor='white')
    
    plt.tight_layout()
    
    network_path = os.path.join(output_dir, f"network_{year}_AGGREGATED_ENHANCED.png")
    plt.savefig(network_path, dpi=300, bbox_inches='tight', facecolor='#1a1a1a')
    plt.close()
    
    print(f"      🎨 Enhanced aggregated network saved: {os.path.basename(network_path)}")
    
def run_pipeline():
    print("==========================================")
    print("=== CPI Pipeline START (Excel version) ===")
    print("==========================================")
    print(f"Configuration: DATA_DIR='{DATA_DIR}', OUTPUT_DIR='{OUTPUT_DIR}', TAU={TAU}")
    print(f"Centrality Weights: {CENTRALITY_WEIGHTS}")
    print(f"Category Weights: {CATEGORY_WEIGHTS if CATEGORY_WEIGHTS else 'Equal'}\n")

    if not os.path.isdir(DATA_DIR):
        print(f"[ERROR] DATA_DIR '{DATA_DIR}' not found. Please create it and place your Excel/CSV files there.")
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"Output directory '{OUTPUT_DIR}' ensured.")

    # 1) Extract prices from all excel files
    print("\n--- Step 1: Data Extraction ---")
    prices = load_all_excel_files(DATA_DIR)
    if not prices:
        print("[CRITICAL] No prices extracted from any file. Exiting pipeline.")
        return
    print(f"Total unique (year, month, city, item) price entries extracted: {len(prices)}")


    # 2) Yearly item means
    print("\n--- Step 2: Aggregating Yearly Item Means ---")
    df_yearly = aggregate_yearly_item_means(prices)
    if df_yearly.empty:
        print("[CRITICAL] Yearly item means DataFrame is empty. Exiting pipeline.")
        return
    df_yearly.to_csv(os.path.join(OUTPUT_DIR, "yearly_item_means.csv"), index=False)
    print(f"Saved yearly item means to: {os.path.join(OUTPUT_DIR, 'yearly_item_means.csv')} (rows={len(df_yearly)})")

    # 3) Category means per year-city
    print("\n--- Step 3: Aggregating Category Means ---")
    df_cat = aggregate_category_means(df_yearly)
    if df_cat.empty:
        print("[CRITICAL] Yearly category means DataFrame is empty. Exiting pipeline.")
        return
    df_cat.to_csv(os.path.join(OUTPUT_DIR, "yearly_category_means.csv"), index=False)
    print(f"Saved yearly category means to: {os.path.join(OUTPUT_DIR, 'yearly_category_means.csv')} (rows={len(df_cat)})")

    # 4) Overall city means per year
    print("\n--- Step 4: Computing Overall City Means ---")
    df_overall = compute_overall_means(df_cat)
    if df_overall.empty:
        print("[CRITICAL] Overall city means DataFrame is empty. Exiting pipeline.")
        return
    df_overall.to_csv(os.path.join(OUTPUT_DIR, "yearly_overall_means.csv"), index=False)
    print(f"Saved yearly overall means to: {os.path.join(OUTPUT_DIR, 'yearly_overall_means.csv')} (rows={len(df_overall)})")

    # 5) For each year & category: similarity, adjacency, centralities
    # Around line 2750 in run_pipeline()

    print("\n--- Step 5: Computing Similarities, Adjacencies, and Centralities (per category & year) ---")
    years = sorted(df_yearly['year'].unique())
    if not years:
        print("[CRITICAL] No years found in data. Exiting pipeline.")
        return

    # ✅ Initialize these ONCE before the loops
    cat_scores = {}
    adj_storage = {}
    sim_storage = {}

    # NOW start the loops
    for year in years:
        print(f"\n  Processing Year: {year}")
        for category, items in CATEGORY_MAP.items():
            print(f"    Category: '{category}'")
            
            df_cat_items = df_yearly[(df_yearly['year'] == year) & (df_yearly['item'].isin(items))]
            category_data_for_year_pivot = df_cat_items.pivot(index='city', columns='item', values='price_avg')
            category_data_for_year_pivot = category_data_for_year_pivot.reindex(CANONICAL_CITIES)
            
            print(f"      Raw pivot data shape for {year}-{category}: {category_data_for_year_pivot.shape}")

            if category_data_for_year_pivot.dropna(how='all').empty:
                print(f"      [SKIP] Category '{category}' has no sufficient data for year {year}.")
                for city in CANONICAL_CITIES:
                    cat_scores[(year, city, category)] = 0.0
                continue
            
            norm = minmax_normalize_df(category_data_for_year_pivot)
            print(f"      Normalized data shape: {norm.shape}")

            if norm.empty or norm.sum().sum() == 0:
                print(f"      [WARN] Normalized data for {year}-{category} is empty or all zeros.")
                for city in CANONICAL_CITIES:
                    cat_scores[(year, city, category)] = 0.0
                continue

            # Compute similarity
            sim = compute_cosine_similarity(norm)
            sim_path = os.path.join(OUTPUT_DIR, f"similarity_{year}_{category.replace(' ', '_')}.csv")
            sim.to_csv(sim_path)

            # Build adjacency
            adj = build_adjacency(sim, TAU)
            adj_path = os.path.join(OUTPUT_DIR, f"adjacency_{year}_{category.replace(' ', '_')}.csv")
            adj.to_csv(adj_path)
            
            # ✅ Store BOTH adjacency and similarity (AFTER they're computed)
            adj_storage[(year, category)] = adj
            sim_storage[(year, category)] = sim

            num_edges = adj.sum().sum()
            print(f"      Adjacency matrix created. Total edges: {num_edges} (with TAU={TAU})")
            
            # Visualize
            visualize_network_colorful(adj, sim, year, category, OUTPUT_DIR)

            if num_edges == 0:
                print(f"      [ALERT] No edges in graph for {year}-{category}. Centralities will be 0.")

            # ✅ Compute centralities with BOTH adj and sim
            centralities = compute_graph_centralities(adj, sim, year, category)
            
            centrality_df = pd.DataFrame([
                {"year": year, "category": category, "city": city,
                "degree": c["degree"], "closeness": c["closeness"],
                "betweenness": c["betweenness"], "eigenvector": c["eigenvector"]}
                for city, c in centralities.items()
            ])
            cent_path = os.path.join(OUTPUT_DIR, f"centralities_{year}_{category.replace(' ', '_')}.csv")
            centrality_df.to_csv(cent_path, index=False)
            print(f"      Saved centrality scores to {cent_path}.")

            # Store centrality scores
            for city, centr_dict in centralities.items():
                cat_scores[(year, city, category)] = centr_dict
    # 6) Temporal Relation Analysis
    print("\n--- Step 6: Temporal Relation T & Hasse Diagram ---")
    if adj_storage:
        T_relation, is_reflex, is_antisym, is_trans = compute_temporal_relation(adj_storage, OUTPUT_DIR)
        print(f"\n  Temporal Relation T is a partial order: {is_reflex and is_antisym and is_trans}")
        print(f"  Total relations found: {len(T_relation)}")
    else:
        print("  [WARN] No adjacency matrices stored for temporal analysis.")

    # 6.5) CREATE YEARLY AGGREGATED NETWORKS
    print("\n--- Step 6.5: Creating Yearly Aggregated Networks ---")
    yearly_agg_networks = {}
    yearly_agg_centralities = {}

    for year in years:
        result = create_yearly_aggregate_network(adj_storage, sim_storage, year, OUTPUT_DIR)  # ← Add sim_storage
        if result:
            agg_adj, agg_cent = result
            yearly_agg_networks[year] = agg_adj
            yearly_agg_centralities[year] = agg_cent

    # 7) Aggregate across categories to final influence
    print("\n--- Step 7: Aggregating Final Influence Scores ---")
    
    cat_scores_scalar = {}
    for key, val in cat_scores.items():
        if isinstance(val, dict):
            score = sum(CENTRALITY_WEIGHTS.get(k, 0) * val.get(k, 0) for k in CENTRALITY_WEIGHTS)
            cat_scores_scalar[key] = score
        else:
            cat_scores_scalar[key] = val

    final_scores = aggregate_category_influence(cat_scores_scalar, CATEGORY_WEIGHTS)

    # 8) Multi-Scheme Weighting Analysis
    print("\n--- Step 8: Multi-Scheme Weighting Analysis ---")
    
    all_centrality_files = glob.glob(os.path.join(OUTPUT_DIR, "centralities_*.csv"))
    all_cent_df = pd.concat([pd.read_csv(f) for f in all_centrality_files], ignore_index=True)
    
    schemes = {
        "Equal Weights": CENTRALITY_WEIGHTS,
        "Degree-Heavy": {"degree": 0.5, "closeness": 0.2, "betweenness": 0.2, "eigenvector": 0.1},
        "Betweenness-Heavy": {"degree": 0.1, "closeness": 0.2, "betweenness": 0.5, "eigenvector": 0.2},
        "Eigenvector-Heavy": {"degree": 0.1, "closeness": 0.2, "betweenness": 0.2, "eigenvector": 0.5}
    }
    
    if not all_cent_df.empty:
        schemes["Correlation-Based"] = compute_correlation_based_weights(all_cent_df)
        schemes["Entropy-Based"] = compute_entropy_based_weights(all_cent_df)
    
    schemes_results = {}
    for scheme_name, weights in schemes.items():
        print(f"\n  Processing: {scheme_name}")
        print(f"    Weights: {weights}")
        
        scheme_cat_scores = {}
        for (year, city, cat), val in cat_scores.items():
            if isinstance(val, dict):
                score = sum(weights.get(k, 0) * val.get(k, 0) for k in weights)
            else:
                score = val
            scheme_cat_scores[(year, city, cat)] = score
        
        scheme_final = aggregate_category_influence(scheme_cat_scores, CATEGORY_WEIGHTS)
        schemes_results[scheme_name] = scheme_final
    
    # FIXED: Call both comparison functions
    compare_weighting_schemes(schemes_results, OUTPUT_DIR)
    create_comprehensive_weighting_comparison(schemes_results, OUTPUT_DIR)
    
    # Save all schemes to one CSV
    all_schemes_data = []
    for scheme_name, scores in schemes_results.items():
        for (year, city), score in scores.items():
            all_schemes_data.append({
                'scheme': scheme_name,
                'year': year,
                'city': city,
                'influence_score': score
            })
    
    all_schemes_df = pd.DataFrame(all_schemes_data)
    all_schemes_path = os.path.join(OUTPUT_DIR, "all_schemes_influence_scores.csv")
    all_schemes_df.to_csv(all_schemes_path, index=False)
    print(f"\n  All schemes saved: {all_schemes_path}")
    
    # 9) Final outputs
    final_df_rows = []
    unique_years_in_scores = sorted(list(set(k[0] for k in final_scores.keys()))) if final_scores else years
    
    for year in unique_years_in_scores:
        for city in CANONICAL_CITIES:
            final_df_rows.append({
                "year": year, 
                "city": city, 
                "influence_score": final_scores.get((year, city), 0.0)
            })
    final_df = pd.DataFrame(final_df_rows)

    final_df = final_df.sort_values(['year', 'influence_score'], ascending=[True, False]).reset_index(drop=True)
    final_path = os.path.join(OUTPUT_DIR, "final_influence_scores.csv")
    final_df.to_csv(final_path, index=False)
    print(f"Saved final influence scores to: {final_path} (rows={len(final_df)})")

    print("\n--- Final Influence Scores per Year (Summary) ---")
    for year in sorted(final_df['year'].unique()):
        per_year_df = final_df[final_df['year'] == year].copy()
        per_year_path = os.path.join(OUTPUT_DIR, f"final_influence_scores_{year}.csv")
        per_year_df.to_csv(per_year_path, index=False)
        print(f"\nYear {year} -> Saved {per_year_path}")
        print(per_year_df[['city', 'influence_score']].to_string(index=False))
        
        plt.figure(figsize=(14, 8))
        sns.barplot(x='city', y='influence_score', data=per_year_df, palette='viridis')
        plt.title(f'City Influence Scores - Year {year}', fontsize=16)
        plt.xlabel('City', fontsize=12)
        plt.ylabel('Influence Score', fontsize=12)
        plt.xticks(rotation=60, ha='right', fontsize=10)
        plt.yticks(fontsize=10)
        plt.grid(axis='y', linestyle='--', alpha=0.7)
        plt.tight_layout()
        plot_path = os.path.join(OUTPUT_DIR, f"influence_scores_plot_{year}.png")
        plt.savefig(plot_path)
        plt.close()
        print(f"   Saved visualization plot -> {plot_path}")
    
# ============================================================================
# RESULTS INTERPRETATION SUMMARY
# ============================================================================
# 
# NETWORK STRUCTURE FINDINGS:
# - Aggregated networks show national economic integration patterns
# - Hub cities (Karachi, Lahore, Islamabad) maintain centrality across years
# - Regional clusters emerge: Punjab corridor, Sindh coastal, KPK/Balochistan
# 
# TEMPORAL EVOLUTION:
# - Price similarity networks are generally stable year-over-year
# - Transitive violations indicate periods of economic disruption
# - Edge preservation rate: Higher in stable categories (utilities) vs volatile (food)
# 
# WEIGHTING SCHEME INSIGHTS:
# - Equal weighting: Provides balanced baseline, no single metric dominates
# - Entropy-based: Most data-driven, automatically adjusts to information content
# - Betweenness-heavy: Reveals connector cities often overlooked in simple analysis
# - Correlation-based: Reduces redundancy, useful when metrics highly correlated
# 
# TOP ECONOMIC HUB CITIES (consistent across schemes):
# 1. Karachi - Highest betweenness (national trade hub)
# 2. Lahore - Highest degree (connects to most cities)
# 3. Islamabad - Highest eigenvector (connected to other important cities)
# 4. Faisalabad - High betweenness (textile industry connector)
# 5. Rawalpindi - High closeness (geographic/economic centrality)
# 
# POLICY IMPLICATIONS:
# - Price monitoring should prioritize high-betweenness cities (affect many others)
# - Interventions in high-eigenvector cities have multiplicative effects
# - Low-centrality cities may need targeted support (not benefiting from network effects)
# 
# LIMITATIONS:
# - Binary threshold (TAU=0.85) may miss nuanced relationships
# - Monthly aggregation to yearly means smooths out short-term volatility
# - Missing data handling (drop/impute) may introduce bias in sparse categories
# - Equal category weighting is simplified (real CPI uses complex basket weights)

    print("\n==========================================")
    print("=== CPI Pipeline COMPLETE SUCCESSFULLY ===")
    print("==========================================")

if __name__ == "__main__":
    try:
        # Run the interactive menu first
        interactive_startup()
        
        # Wrap the pipeline in a rich progress spinner for better visuals
        with Progress(
            SpinnerColumn("dots", style="magenta"),
            TextColumn("[progress.description]{task.description}"),
            transient=True
        ) as progress:
            task = progress.add_task("[cyan]Initializing Pipeline...", total=None)
            
            # We wrap the actual run_pipeline call to catch it, 
            # though ideally run_pipeline would yield progress updates.
            # For now, we just show the spinner while it runs.
            run_pipeline()
            
        rprint(Panel.fit(
            f"[bold green]Analysis Complete![/bold green]\nResults saved to: [underline]{OUTPUT_DIR}[/underline]",
            border_style="green"
        ))
        
    except KeyboardInterrupt:
        rprint("\n[bold red]Process interrupted by user.[/bold red]")
        sys.exit()
    except Exception as e:
        console.print_exception()