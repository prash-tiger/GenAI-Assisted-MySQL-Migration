# Migration Report

Run: 2025-09-30 19:09:39.293856

## schema_sql

```sql
```sql
CREATE TABLE Customers (
  customer_id INT PRIMARY KEY,
  customer_name VARCHAR(255) NOT NULL,
  address VARCHAR(255) NOT NULL,
  phone_number INT NOT NULL,
  email VARCHAR(255) UNIQUE NOT NULL,
  join_date DATE NOT NULL
);

CREATE TABLE Inventory (
  product_id INT PRIMARY KEY,
  product_name VARCHAR(255) NOT NULL,
  category VARCHAR(255) NOT NULL,
  quantity_in_stock INT NOT NULL DEFAULT 0,
  price_per_unit DECIMAL(10, 2) NOT NULL
);

CREATE TABLE Sales (
  sale_id INT PRIMARY KEY,
  customer_id INT NOT NULL,
  product_id INT NOT NULL,
  quantity INT NOT NULL DEFAULT 1,
  sale_date DATE NOT NULL,
  total_amount DECIMAL(10, 2) NOT NULL,
  FOREIGN KEY (customer_id) REFERENCES Customers(customer_id),
  FOREIGN KEY (product_id) REFERENCES Inventory(product_id)
);
```
```

## validation_sql

```sql
```sql
-- 1. Count rows in CUSTOMERS, INVENTORY, SALES
SELECT 
    (SELECT COUNT(*) FROM CUSTOMERS) AS customers_count,
    (SELECT COUNT(*) FROM INVENTORY) AS inventory_count,
    (SELECT COUNT(*) FROM SALES) AS sales_count;

-- 2. Verify every SALES.customer_id exists in CUSTOMERS
SELECT 
    S.customer_id
FROM 
    SALES S
LEFT JOIN 
    CUSTOMERS C ON S.customer_id = C.customer_id
WHERE 
    C.customer_id IS NULL;

-- 3. Verify every SALES.product_id exists in INVENTORY
SELECT 
    S.product_id
FROM 
    SALES S
LEFT JOIN 
    INVENTORY I ON S.product_id = I.product_id
WHERE 
    I.product_id IS NULL;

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
    "query": "-- 1. Count rows in CUSTOMERS, INVENTORY, SALES\nSELECT \n    (SELECT COUNT(*) FROM CUSTOMERS) AS customers_count,\n    (SELECT COUNT(*) FROM INVENTORY) AS inventory_count,\n    (SELECT COUNT(*) FROM SALES) AS sales_count",
    "result": [
      [
        55,
        50,
        60
      ]
    ]
  },
  {
    "query": "-- 2. Verify every SALES.customer_id exists in CUSTOMERS\nSELECT \n    S.customer_id\nFROM \n    SALES S\nLEFT JOIN \n    CUSTOMERS C ON S.customer_id = C.customer_id\nWHERE \n    C.customer_id IS NULL",
    "result": []
  },
  {
    "query": "-- 3. Verify every SALES.product_id exists in INVENTORY\nSELECT \n    S.product_id\nFROM \n    SALES S\nLEFT JOIN \n    INVENTORY I ON S.product_id = I.product_id\nWHERE \n    I.product_id IS NULL",
    "result": []
  },
  {
    "query": "-- 4. Total of SALES.total_amount\nSELECT \n    SUM(total_amount) AS total_sales\nFROM \n    SALES",
    "result": [
      [
        "35544.29"
      ]
    ]
  }
]

## translated_sql

```sql
Converting Oracle PL/SQL Code to MySQL Stored Procedures
==========================================================

Below are the equivalent MySQL stored procedures and functions for the provided Oracle PL/SQL code.

### Procedure to Get Monthly Sales

```sql
DELIMITER //

CREATE PROCEDURE GetMonthlySales(
  IN p_month INT,
  IN p_year INT,
  OUT result CURSOR
)
BEGIN
  OPEN result FOR
  SELECT DATE_FORMAT(sale_date, '%Y-%m') AS sale_month,
         SUM(total_amount) AS total_sales
  FROM SALES
  WHERE MONTH(sale_date) = p_month
    AND YEAR(sale_date) = p_year
  GROUP BY DATE_FORMAT(sale_date, '%Y-%m');
END //

DELIMITER ;
```

### Function to Check Reorder Point for Inventory

```sql
DELIMITER //

CREATE FUNCTION NeedReorder(p_product_id INT) RETURNS BOOLEAN
BEGIN
  DECLARE qty INT;
  SET qty = (SELECT quantity_in_stock
              FROM INVENTORY
              WHERE product_id = p_product_id);
  RETURN qty < 100;
END //

DELIMITER ;
```

### Sample Business Query: Get Top 5 Customers by Total Purchase

MySQL uses the `LIMIT` clause instead of `FETCH FIRST` to limit the number of rows returned:

```sql
SELECT c.customer_name, SUM(s.total_amount) AS total_purchase
FROM SALES s
JOIN CUSTOMERS c ON s.customer_id = c.customer_id
GROUP BY c.customer_name
ORDER BY total_purchase DESC
LIMIT 5;
```

### Example Usage

To call the stored procedure `GetMonthlySales` and retrieve the results:

```sql
CALL GetMonthlySales(12, 2022, @result);
SELECT * FROM (SELECT * FROM @result) AS t;
```

To use the `NeedReorder` function:

```sql
SELECT NeedReorder(123) AS need_reorder;
```

To execute the business query:

```sql
-- Execute the business query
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
    year, month;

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

-- Low Stock Items
SELECT 
    product_name, 
    quantity_in_stock
FROM 
    products
WHERE 
    quantity_in_stock < 100
ORDER BY 
    quantity_in_stock ASC;
```
```

