import os
from dotenv import load_dotenv

load_dotenv()

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://ssales:ssales@localhost:5433/ssales")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017/?directConnection=true")
MONGO_DB = os.getenv("MONGO_DB", "ssales")

SQL_SHOPS = "shops"
SQL_PURCHASES = "purchases"
SQL_DATATABLE = "data_table"

#MONGO_CUSTOMERS = "customers"
#MONGO_PRODUCTS = "products"
MONGO_PURCHASES = "purchases"
MONGO_DATATABLE = "data_table"


# Database split map SQL 12/ noSQL 12/ Both 12

#small and exact data
SQL_DB = [
    "Country","Region","City","Unit_Price", "Discount_Percentage", "Cost_Amount", "Profit", "Payment_Method","Sales_Representative", "Promotion_Code","Inventory_Level","Store_Name",
]

#flexible data 
NOSQL_DB =["Customer_Name","Customer_Age","Customer_Gender","Customer_Segment","Product_Name","Product_Subcategory","Shipping_Method","Delivery_Days","Return_Flag","Return_Reason","Customer_Rating","Order_Year",
]
# Data that both need for join and filttering
BOTH_DB =["Transaction_ID","Order_ID","Customer_ID","Store_ID","Product_ID","Order_Time","Order_Status","Sales_Channel","Product_Category","Quantity","Sales_Amount","Order_Date",
]


KEYS = [
    "Transaction_ID","Order_ID","Customer_ID","Store_ID","Product_ID"
]

#User shoudl not touch otherwise need to calculate later again
CALCULATED = [
    "Sales_Amount", "Profit", "Order_Year"
]

EVERYTHING = SQL_DB + NOSQL_DB+BOTH_DB

WORKER_TIME = float(os.getenv("WORKER_TIME", "1"))

def owner_of(column):
    if column in BOTH_DB:
        return "both"
    if column in SQL_DB:
        return "sql"
    if column in NOSQL_DB:
        return "nosql"
    raise KeyError(f"Unknown column: {column}")

def validate_ownership():
    groups = {"SQL_DB":SQL_DB, "NOSQL_DB":NOSQL_DB, "BOTH_DB":BOTH_DB}
    for name, cols in groups.items():
        if len(cols) != 12 or len(set(cols)) != 12:
            raise ValueError(f"{name} must have 12 columns no has: {len(set(cols))}")
    if len(set(SQL_DB + NOSQL_DB+BOTH_DB)) != 36:
        raise ValueError("Column appears in different groups")

