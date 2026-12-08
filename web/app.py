
import os
import sys

from flask import Flask, render_template

# Locate the main ShopEasy project folder
PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

sys.path.insert(0, PROJECT_ROOT)

import database as db

app = Flask(__name__)

# Initialize the existing ShopEasy database
db.init_db()
print("DATABASE LOCATION:", db.DB_PATH)
print("DATABASE EXISTS:", os.path.exists(db.DB_PATH))
print("DATABASE PRODUCTS:", len(db.get_products()))


@app.route("/")
def home():
    products = db.get_products()
    print("HOME ROUTE PRODUCT COUNT:", len(products))
    
    print("PRODUCT COUNT:", len(products))
    print("PRODUCTS:", products)

    return render_template(
        "index.html",
        products=products
    )


if __name__ == "__main__":
  app.run(debug=True, port=5001)
