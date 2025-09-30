# GenAI-Assisted Data Migration Project

This project implements a Generative AI-assisted migration of retail data from CSV files to a MySQL database.

## Project Structure

```
.
├── data/
│   ├── raw/        # Original CSV files
│   └── processed/  # Transformed and validated data
├── notebooks/      # Jupyter notebooks for each phase
├── scripts/        # Utility scripts and SQL files
└── docs/          # Project documentation
```

## Project Phases

1. **Schema Design**
   - Analysis of CSV structures
   - MySQL schema generation
   - Data dictionary creation

2. **Data Import & Validation**
   - CSV to MySQL data loading
   - Data validation and integrity checks
   - Row counts and constraint verification

3. **Query Translation**
   - SQL/PLSQL to MySQL syntax conversion
   - Business logic migration
   - Query validation

4. **Automated Testing**
   - Data quality tests
   - Business logic verification
   - Edge case handling

5. **BI Reporting**
   - KPI calculations
   - Performance metrics
   - Visualization preparation

## Setup Instructions

1. Place CSV files in the `data/raw` directory
2. Install required Python packages (requirements.txt)
3. Configure MySQL connection in config files
4. Run notebooks in sequence for each phase

## Dependencies

- Python 3.8+
- MySQL 8.0+
- Required Python packages:
  - pandas
  - mysql-connector-python
  - jupyter
  - numpy
  - matplotlib
  - seaborn