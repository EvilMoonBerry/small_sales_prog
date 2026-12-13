# Sales data in different databases

An aplication that stores given data across a SQLdatabase (PostgreSQL) and NoSQL database (MongoDB).
User can search and modify exsisting data

> [!IMPORTANT]
>DECLARATION OF USE OF AI: Anthropic: Claude was used help with creating Dockerfile and compose.yaml and debugging code 

|Requirement | |
|------------|-|
|A program that uses SQL and NoSQLdatabase|PostgreSQL and MongoDB|
|Sales data is split 1/3 in SQL 1/3 in NoSQL and 1/3 both|36 given columns are split 12/12/12 by ownership map|
|User can search for all data that exists in the databases and individually each database. Allow the user to modify the data| User can search data that exists in the databases and individually each database and modify exsisting data but can not add or delete data|
|Implement a replication protocol in your system|SIngle-leader asynchronous replication|

## Running the program

### Docker
```
git clone <this repository>
cd small_sales_prog
docker compose up -d --build
python -m app.worker
```
Then open http://localhost:8000/

### Without Docker
Databases still running docker but API and worker runs on machine
```
docker compose --profile tools up -d postgres mongo adminer mongo-express
python3 -m venv .venv && source .venv/bin/active
pip install -r requirements.txt
cp .env.example .env
python -m app.startup
uvicorn app.api:app --reload --port 8000
python -m app.worker
```
Stop and start again from empty database
```
docker compose --profile tools down -v
docker compose --profile tools up -d --build
```

## Using the program
User can look through the data by choosing Sales and Data dictionary then all data, SQL or NoSQL and search.
Colorcoded SQL, NoSQL and both tells the user where each column is stored. Found in shows which database matched.

By clicking a row opens the record panel with details of the values shared and non shared. Cliking "edit" from the record panel enables editing and shows the fields that can be edited.

## For testing

For import report view:
```
docker compose logs -f api
```
To start database viewers:
```
docker compose --profile tools up -d
```

## How tha data is split

|Both | SQL (PostgreSQL)|NoSQL (MongoDB)|
| ---- | ---- | ---- |
| Unit_price | Transaction_ID | Customer_Name |
| Discount_Percentage | Customer_ID | Customer_Age|
| Cost_Amount | Order_ID | Customer_Gender |
| Profit | Product_ID | Customer_Segmant |
| Payment_Method | Store_ID | Product_Name |
| Promotion_Code | Order_Date | Product_Subcategory |
| Sales_Representative | Order_Time | Shipping_Method |
| Inventory_Level | Order_Status | Deliver_Days |
| Store_Name | Sales_Channel | Return_Flag |
| Country | Product_Category | Return_Reson |
| Region | Qunatity | Customer_Rating |
| City | Sales_Amount | Order_Year |

- Both: Keys and core facts both databases need for searching
- SQL: Money, store details and exact values that need transactions and constraints
- NoSQL: Flexible and descriptive values

## Replication
PostgreSQL works as leader. Shared values are only ever written in PostgreSQL and API never writes them to MongoDB.
An edit updates the row, increases its version and inserts an event into the outbox table all in one transaction. Replication can pe paused and resumed. Edit waits in the outbox until resumed. conflictedits are prevented with locking and linked values are recalculated.

## Limitations
- Records can be only edited not deleted or added
- Replication runs only one way and MongoDB values are not copied enywhere
- Limited error handling