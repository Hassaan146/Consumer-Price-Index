# CPI Network Analysis Pipeline - Discrete Structures Project

**Course:** Discrete Structures  
**Institution:** FAST-NUCES  
**Academic Year:** Fall 2025

## 👥 Team Members

|    Name     |    Roll Number   |             Contribution                |
|-------------|------------------|-----------------------------------------|
| **Ali**     | [Roll: 24i-0623] | Data Extraction & Mathematical Modeling |
| **Hassaan** | [Roll: 24i-0717] |       Network Analysis Algorithms       |
| **Taha**    | [Roll: 24i-0584] |             Visualizations              |

---

## 📋 Table of Contents

1. [Project Overview](#project-overview)
2. [System Requirements](#system-requirements)
3. [Installation Guide](#installation-guide)
4. [Data Setup](#data-setup)
5. [Running the Pipeline](#running-the-pipeline)
6. [Understanding the Output](#understanding-the-output)
7. [Troubleshooting](#troubleshooting)
8. [Demo Video](#demo-video)

---

## 🎯 Project Overview

This project analyzes **Consumer Price Index (CPI)** data from Pakistan Bureau of Statistics to construct temporal networks of cities based on price similarity patterns. Using discrete mathematics concepts (relations, partial orders, graph theory), we model economic connections between 17 Pakistani cities across 7 product categories over multiple years.

### Key Features:
- ✅ Multi-year temporal network analysis (2023-2025)
- ✅ Cosine similarity-based city relationships
- ✅ 4 centrality measures (Degree, Closeness, Betweenness, Eigenvector)
- ✅ 6 weighting schemes for influence scoring
- ✅ Hasse diagram for partial order visualization
- ✅ Interactive menu-driven interface
- ✅ Comprehensive visual outputs (50+ plots/heatmaps)

---

## 💻 System Requirements

### Operating System
- **Windows 10/11** (Recommended)
- *Note: Code may work on macOS/Linux but is optimized for Windows*

### Software Requirements
- **Python 3.10+** (Latest version recommended)
- **IDE:** Visual Studio Code (Recommended) or PyCharm
- **RAM:** Minimum 8GB (16GB recommended for large datasets)
- **Storage:** 500MB free space for outputs

---

## 📦 Installation Guide

### Step 1: Install Python

1. Download Python from [python.org](https://www.python.org/downloads/)
2. During installation, **CHECK** "Add Python to PATH"
3. Verify installation:
   ```bash
   python --version
   ```
   Should output: `Python 3.x.x`

### Step 2: Install Visual Studio Code (Optional but Recommended)

1. Download from [code.visualstudio.com](https://code.visualstudio.com/)
2. Install the **Python Extension** (by Microsoft) from VS Code marketplace

### Step 3: Set Up Project Directory

```bash
# Create project folder
mkdir CPI_Network_Analysis
cd CPI_Network_Analysis

# Download the project files
# Place cpi_pipeline_excel.py in this folder
```

### Step 4: Install Required Python Libraries

Open **Command Prompt** or **VS Code Terminal** in the project directory and run:

```bash
pip install pandas numpy networkx scipy openpyxl matplotlib seaborn rich questionary
```

#### Library Breakdown:

|    Library    |                   Purpose                  | Version|
|---------------|--------------------------------------------|--------|
| `pandas`      | Data manipulation and CSV/Excel handling   | Latest |
| `numpy`       | Numerical computations (cosine similarity) | Latest |
| `networkx`    | Graph creation and centrality calculations | Latest |
| `scipy`       | Scientific computing utilities             | Latest |
| `openpyxl`    | Excel file reading (.xlsx)                 | Latest |
| `matplotlib`  | Plotting network visualizations            | Latest |
| `seaborn`     | Statistical visualizations (heatmaps)      | Latest |
| `rich`        | Beautiful terminal UI (interactive menu)   | Latest |
| `questionary` | Interactive prompts                        | Latest |

#### Verify Installation:

```bash
python -c "import pandas, numpy, networkx, matplotlib; print('All libraries installed successfully!')"
```

---

## 📁 Data Setup

### Step 1: Create Data Directory

In your project folder, create a folder named `excelsheets`:

```
CPI_Network_Analysis/
├── cpi_pipeline_excel.py
├── excelsheets/          ← Create this folder
│   ├── January2023.xlsx
│   ├── February2023.xlsx
│   └── ...
└── output_0.65/          ← Will be auto-created
```

### Step 2: Download CPI Data

1. Visit: [Pakistan Bureau of Statistics - CPI](https://www.pbs.gov.pk/publications/consumer-price-index-cpi)
2. Download monthly Excel files for desired years (2023-2025)
3. **Important:** Files must be named in format: `MonthYYYY.xlsx`
   - ✅ Correct: `April2024.xlsx`, `January2023.xlsx`
   - ❌ Wrong: `april_2024.xlsx`, `CPI_Jan_2023.xlsx`

### Step 3: File Format Requirements

Your Excel files should contain:
- **17 Cities:** Islamabad, Rawalpindi, Gujranwala, Sialkot, Lahore, Faisalabad, Sargodha, Multan, Bahawalpur, Karachi, Hyderabad, Sukkur, Larkana, Peshawar, Bannu, Quetta, Khuzdar
- **51 Items** (see project description for full list)
- **Format:** Rows = Items, Columns = Cities with price data

---

## 🚀 Running the Pipeline

### Method 1: Interactive Menu (Recommended)

```bash
python cpi_pipeline_excel.py
```

You'll see a beautiful interactive menu:

```
╔══════════════════════════════════════════════════════════════╗
║         CPI NETWORK ANALYSIS PIPELINE                        ║
║         Pakistan Bureau of Statistics (PBS) Data             ║
╚══════════════════════════════════════════════════════════════╝

Select an Action:
  🚀 Run Analysis Pipeline
  ⚙️  Configure Settings
  📚 View Documentation
  ❌ Exit
```

**Navigation:**
- Use **Arrow Keys** to select options
- Press **Enter** to confirm
- Configure TAU (similarity threshold) in settings before running

### Method 2: Direct Execution (Advanced)

Edit the configuration variables in `cpi_pipeline_excel.py`:

```python
DATA_DIR = "excelsheets"   # Your Excel files folder
OUTPUT_DIR = "output_0.65"  # Output folder name
TAU = 0.65                  # Similarity threshold (0.0 - 1.0)
```

Then run:
```bash
python cpi_pipeline_excel.py
```

### Configuration Parameters

#### TAU (Similarity Threshold)
Controls network density by setting minimum cosine similarity for edge creation:

| TAU Value |  Network Density  |                 Use Case                       |
|-----------|-------------------|------------------------------------------------|
| 0.60      | Dense (65-75%)    | Exploratory analysis, see all connections      |
| 0.70      | Moderate (40-50%) | Balanced view, regional clusters visible       |
| **0.75**  | **Recommended**   | Sweet spot - preserves structure, filters noise|
| 0.85      | Sparse (12-18%)   | Only strongest relationships, may fragment     |

**Our Testing:**
- Ran pipeline at **TAU = 0.65, 0.75, 0.85**
- Found **0.75** provides optimal balance
- At **0.65:** Only 2 relations in Clothing (2024-2025) → Too restrictive
- At **0.85:** Fruits & Vegetables (2024-2025) disconnected → Over-filtered

---

## 📊 Understanding the Output

After running the pipeline, the `output_0.65/` folder (or your chosen output directory) will contain:

### 1. **CSV Files** (Data Outputs)

|               File                 |                 Description               |    Size   |
|------------------------------------|-------------------------------------------|-----------|
| `yearly_item_means.csv`            | Average price per item, city, year        |   ~5KB    |
| `yearly_category_means.csv`        | Average price per category (7 categories) |   ~3KB    |
| `yearly_overall_means.csv`         | Overall city price averages               |   ~1KB    |
| `similarity_YEAR_CATEGORY.csv`     | 17x17 cosine similarity matrices          | ~1KB each |
| `adjacency_YEAR_CATEGORY.csv`      | Binary adjacency matrices (edges)         | ~1KB each |
| `centralities_YEAR_CATEGORY.csv`   | 4 centrality measures per city            | ~2KB each |
| `final_influence_scores.csv`       | **Main Output:** City rankings by year    |   ~5KB    |
| `all_schemes_influence_scores.csv` | Rankings across 6 weighting schemes       |   ~15KB   |
| `weighting_schemes_comparison.csv` | Top 5 cities per scheme                   |   ~3KB    |

### 2. **Visualizations** (PNG Files)

#### Network Diagrams (42+ files)
- `network_YEAR_CATEGORY_colorful.png` - Color-coded similarity networks
  - **Node size** = Degree centrality
  - **Node color** = Betweenness centrality
  - **Edge color** = Similarity strength (rainbow gradient)
  - **Edge width** = Proportional to similarity

- `network_YEAR_AGGREGATED_ENHANCED.png` - Unified view across all 7 categories

#### Comparison Plots
- `comprehensive_comparison_YEAR.png` - 6 weighting schemes side-by-side
- `comparison_schemes_YEAR.png` - Top 10 cities per scheme
- `ranking_heatmap_YEAR.png` - City rank changes across schemes
- `influence_scores_plot_YEAR.png` - Bar chart of final city rankings

#### Temporal Analysis
- `hasse_diagram_corrected.png` - **Partial order visualization**
  - Shows temporal relations: `Gy,c T Gy',c` (edge inclusion over time)
  - Verifies reflexive, antisymmetric, transitive properties

### 3. **Key Output Interpretation**

#### Final Influence Scores (`final_influence_scores.csv`)
```csv
year,city,influence_score
2023,Karachi,0.742
2023,Lahore,0.718
2023,Islamabad,0.695
...
```

**Interpretation:**
- **High score (>0.7):** Major economic hub, high centrality across metrics
- **Medium score (0.4-0.7):** Regional importance, some national connections
- **Low score (<0.4):** Peripheral city, isolated price dynamics

#### Centrality Measures Meaning

|      Metric     |        What It Means          |         High Score Indicates          |
|-----------------|-------------------------------|---------------------------------------|
| **Degree**      | # of similar cities           | Follows national price trends         |
| **Closeness**   | Speed of price propagation    | Central position, shocks spread fast  |
| **Betweenness** | Bridge between regions        | Critical connector, controls pathways |
| **Eigenvector** | Connected to important cities | Part of elite economic network        |

---

## 🔧 Troubleshooting

### Common Issues & Solutions

#### 1. **ModuleNotFoundError: No module named 'X'**
```bash
# Solution: Install missing library
pip install X

# Or reinstall all:
pip install pandas numpy networkx scipy openpyxl matplotlib seaborn rich questionary
```

#### 2. **FileNotFoundError: DATA_DIR 'excelsheets' is empty**
**Problem:** No Excel files found  
**Solution:**
- Check folder name is exactly `excelsheets`
- Verify files are named `MonthYYYY.xlsx` (e.g., `April2024.xlsx`)
- Ensure files are `.xlsx` format (not `.xls` or `.csv`)

#### 3. **No edges in graph for YEAR-CATEGORY**
**Problem:** TAU threshold too high, no city pairs meet similarity requirement  
**Solution:**
- Lower TAU value (try 0.65 or 0.70)
- Check if category has sufficient data (some months may be missing)

#### 4. **Memory Error / Program Crashes**
**Problem:** Insufficient RAM for large datasets  
**Solution:**
- Close other applications
- Process fewer years at once
- Increase virtual memory (Windows: System Properties → Performance Settings)

#### 5. **Hasse Diagram is Empty**
**Problem:** No temporal relations found due to strict edge inclusion  
**Solution:**
- Use "soft subset" tolerance (already implemented: tolerance=0.2)
- Lower TAU threshold to create more edges

#### 6. **Excel Cells with Merged Headers / Weird Column Names**
**Problem:** PBS Excel files have inconsistent formatting  
**Solution:**
- Our code auto-detects header rows
- If still fails, manually clean Excel files:
  - Unmerge cells
  - Rename columns to match city names
  - Remove extra rows above the data table

---

## 🎥 Demo Video

**YouTube Link:** [INSERT_YOUR_YOUTUBE_LINK_HERE]

**Video Contents (8-10 minutes):**
1. Introduction & Problem Context (1 min)
2. Mathematical Modeling Details (2 min)
3. Code Walkthrough (2 min)
4. Visualization Comparison (2 min)
5. Interpretation of Results (1.5 min)
6. Conclusion & Submission (30 sec)

---

## 📂 Project Structure

```
CPI_Network_Analysis/
├── cpi_pipeline_excel.py          # Main pipeline code
├── README.md                        # This file
├── PROJECT_DOCUMENTATION.md         # Detailed technical docs
├── excelsheets/                     # Input data (create this)
│   ├── January2023.xlsx
│   ├── February2023.xlsx
│   ├── ...
│   └── December2025.xlsx
└── output_0.65/                     # Results (auto-generated)
    ├── *.csv                        # Data outputs
    ├── *.png                        # Visualizations
    └── hasse_diagram_corrected.png  # Temporal relation
```

---

## 📈 Expected Runtime

|     Dataset Size    | Processing Time |
|---------------------|-----------------|
| 12 months (1 year)  |   ~2-3 minutes  |
| 24 months (2 years) |   ~5-7 minutes  |
| 36 months (3 years) |  ~10-15 minutes |

*Times vary based on system specs and TAU value*

---

## 🆘 Getting Help

If you encounter issues:

1. **Check Error Messages:** Read the terminal output carefully
2. **Verify Data Format:** Ensure Excel files match requirements
3. **Review Configuration:** Confirm DATA_DIR, OUTPUT_DIR, TAU settings
4. **Consult Documentation:** See `PROJECT_DOCUMENTATION.md` for details
5. **Contact Team:**
   - Ali (Data/Modeling issues)
   - Hassaan (Algorithm/Network issues)
   - Taha (Visualization issues)

---

## 📝 Quick Start Checklist

- [ ] Python 3.10+ installed
- [ ] All libraries installed (`pip install ...`)
- [ ] `excelsheets/` folder created
- [ ] CPI Excel files downloaded and renamed correctly
- [ ] `cpi_pipeline_excel.py` in project root
- [ ] Run `python cpi_pipeline_excel.py`
- [ ] Configure TAU if needed
- [ ] Select "Run Analysis Pipeline"
- [ ] Wait for completion
- [ ] Check `output_0.65/` folder for results

---

## 📜 License & Citation

**Academic Project** - Discrete Structures Fall 2025  
**Data Source:** Pakistan Bureau of Statistics (PBS)  
**Team:** Ali, Hassaan, Taha

If you use or reference this project, please cite:
```
Ali, Hassaan, & Taha. (2025). Temporal and Category-Based Price Similarity 
Network Analysis of Pakistani Cities Using CPI Data. Discrete Structures Course Project.
```

---

## ✨ Acknowledgments

- **Instructor:** Dr Arshad Islam
- **Data Provider:** Pakistan Bureau of Statistics
- **Libraries:** NetworkX, Pandas, Matplotlib communities

---

**Last Updated:** November 2025  
**Version:** 2.0  
**Status:** ✅ Production Ready
