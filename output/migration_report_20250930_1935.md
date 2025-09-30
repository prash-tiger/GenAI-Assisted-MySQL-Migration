# Migration Report

Run: 2025-09-30 19:35:18.469911

## csv_files

[
  "CUSTOMERS.csv",
  "INVENTORY.csv",
  "SALES.csv"
]

## schema_sql

```sql
```sql
CREATE TABLE Customers (
  customer_id INT AUTO_INCREMENT,
  customer_name VARCHAR(255) NOT NULL,
  address VARCHAR(255) NOT NULL,
  phone_number INT NOT NULL,
  email VARCHAR(255) UNIQUE NOT NULL,
  join_date DATE NOT NULL,
  PRIMARY KEY (customer_id)
);

CREATE TABLE Inventory (
  product_id INT AUTO_INCREMENT,
  product_name VARCHAR(255) NOT NULL,
  category VARCHAR(255) NOT NULL,
  quantity_in_stock INT NOT NULL DEFAULT 0,
  price_per_unit FLOAT NOT NULL,
  PRIMARY KEY (product_id)
);

CREATE TABLE Sales (
  sale_id INT AUTO_INCREMENT,
  customer_id INT NOT NULL,
  product_id INT NOT NULL,
  quantity INT NOT NULL,
  sale_date DATE NOT NULL,
  total_amount FLOAT NOT NULL,
  PRIMARY KEY (sale_id),
  FOREIGN KEY (customer_id) REFERENCES Customers(customer_id),
  FOREIGN KEY (product_id) REFERENCES Inventory(product_id)
);
```
```

## import_summary

[
  {
    "table": "CUSTOMERS",
    "rows_loaded": 80
  },
  {
    "table": "INVENTORY",
    "rows_loaded": 50
  },
  {
    "table": "SALES",
    "rows_loaded": 100
  }
]

## validation_sql

```sql
```sql
-- 1. Count rows in CUSTOMERS, INVENTORY, SALES
SELECT 
    (SELECT COUNT(*) FROM CUSTOMERS) AS customer_count,
    (SELECT COUNT(*) FROM INVENTORY) AS inventory_count,
    (SELECT COUNT(*) FROM SALES) AS sales_count;

-- 2. Verify every SALES.customer_id exists in CUSTOMERS
SELECT 
    s.customer_id
FROM 
    SALES s
LEFT JOIN 
    CUSTOMERS c ON s.customer_id = c.customer_id
WHERE 
    c.customer_id IS NULL;

-- 3. Verify every SALES.product_id exists in INVENTORY
SELECT 
    s.product_id
FROM 
    SALES s
LEFT JOIN 
    INVENTORY i ON s.product_id = i.product_id
WHERE 
    i.product_id IS NULL;

-- 4. Total of SALES.total_amount
SELECT 
    SUM(total_amount) AS total_sales
FROM 
    SALES;
```
```

## validation_results

[
  {
    "query": "-- 1. Count rows in CUSTOMERS, INVENTORY, SALES\nSELECT \n    (SELECT COUNT(*) FROM CUSTOMERS) AS customer_count,\n    (SELECT COUNT(*) FROM INVENTORY) AS inventory_count,\n    (SELECT COUNT(*) FROM SALES) AS sales_count",
    "result": [
      [
        55,
        50,
        60
      ]
    ]
  },
  {
    "query": "-- 2. Verify every SALES.customer_id exists in CUSTOMERS\nSELECT \n    s.customer_id\nFROM \n    SALES s\nLEFT JOIN \n    CUSTOMERS c ON s.customer_id = c.customer_id\nWHERE \n    c.customer_id IS NULL",
    "result": []
  },
  {
    "query": "-- 3. Verify every SALES.product_id exists in INVENTORY\nSELECT \n    s.product_id\nFROM \n    SALES s\nLEFT JOIN \n    INVENTORY i ON s.product_id = i.product_id\nWHERE \n    i.product_id IS NULL",
    "result": []
  },
  {
    "query": "-- 4. Total of SALES.total_amount\nSELECT \n    SUM(total_amount) AS total_sales\nFROM \n    SALES",
    "result": [
      [
        35544.29027366638
      ]
    ]
  }
]

## translated_sql

```sql
Converting Oracle PL/SQL to MySQL Stored Procedures and Functions
===============================================================

### Procedure to Get Monthly Sales

MySQL does not support the `SYS_REFCURSOR` data type like Oracle does. Instead, you can create a stored procedure that calculates and returns the monthly sales without an output parameter.

```sql
DELIMITER //

CREATE PROCEDURE GetMonthlySales(IN p_month INT, IN p_year INT)
BEGIN
    SELECT DATE_FORMAT(sale_date, '%Y-%m') AS sale_month,
           SUM(total_amount) AS total_sales
    FROM SALES
    WHERE MONTH(sale_date) = p_month
      AND YEAR(sale_date) = p_year
    GROUP BY DATE_FORMAT(sale_date, '%Y-%m');
END//

DELIMITER ;
```

### Function to Check Reorder Point for Inventory

In MySQL, you can create a function that returns a boolean value based on the inventory quantity.

```sql
DELIMITER //

CREATE FUNCTION NeedReorder(p_product_id INT) RETURNS BOOLEAN
BEGIN
    DECLARE qty INT;
    SELECT quantity_in_stock INTO qty
    FROM INVENTORY
    WHERE product_id = p_product_id;
    IF qty < 100 THEN
       RETURN TRUE;
    ELSE
       RETURN FALSE;
    END IF;
END//

DELIMITER ;
```

Alternatively, you can simplify the function using a single statement:

```sql
DELIMITER //

CREATE FUNCTION NeedReorder(p_product_id INT) RETURNS BOOLEAN
RETURN (SELECT quantity_in_stock < 100 FROM INVENTORY WHERE product_id = p_product_id);

DELIMITER ;
```

### Sample Business Query: Get Top 5 Customers by Total Purchase

The Oracle query uses `FETCH FIRST 5 ROWS ONLY` to limit the result set. In MySQL, you can achieve the same result using `LIMIT`.

```sql
SELECT c.customer_name, SUM(s.total_amount) AS total_purchase
FROM SALES s
JOIN CUSTOMERS c ON s.customer_id = c.customer_id
GROUP BY c.customer_name
ORDER BY total_purchase DESC
LIMIT 5;
```

Example Use Cases
---------------

To call the `GetMonthlySales` procedure:

```sql
CALL GetMonthlySales(6, 2022);
```

To use the `NeedReorder` function:

```sql
SELECT NeedReorder(123) AS reorder_needed;
```

To execute the sample business query:

```sql
SELECT c.customer_name, SUM(s.total_amount) AS total_purchase
FROM SALES s
JOIN CUSTOMERS c ON s.customer_id = c.customer_id
GROUP BY c.customer_name
ORDER BY total_purchase DESC
LIMIT 5;
```
```

## bi_sql

```sql
```sql
-- Monthly Sales Trend
SELECT 
    YEAR(order_date) AS year, 
    MONTH(order_date) AS month, 
    SUM(total_amount) AS total_sales
FROM 
    orders
GROUP BY 
    YEAR(order_date), 
    MONTH(order_date)
ORDER BY 
    year, 
    month;

-- Top 5 Customers
SELECT 
    customer_name, 
    SUM(total_amount) AS total_spent
FROM 
    orders
GROUP BY 
    customer_name
ORDER BY 
    total_spent DESC
LIMIT 5;

-- Low Stock
SELECT 
    product_name, 
    stock_quantity
FROM 
    products
WHERE 
    stock_quantity < 100
ORDER BY 
    stock_quantity ASC;
```
```

