# Pharmacy Management System

A desktop Pharmacy Management System built with Python for managing inventory, medicines, categories, sales, purchases, suppliers, customers, and reporting with role-based access control.

## Features

* **Authentication & Role-Based Permissions**: Secure user login, session tracking, and granular permission checks (`app/auth/`).

* **Dashboard & Analytics**: Overview cards and interactive charts for daily operations, stock levels, and financial metrics.

* **Inventory & Medicine Management**: Track medicine catalog details, categories, stock quantities, batch/expiry tracking, and low-stock notifications.

* **Sales & Point of Sale**: Process customer sales, record transactions, and track customer histories.

* **Purchases & Supplier Management**: Manage supplier records and restock inventory through purchase orders.

* **Reporting & Activity Logs**: Generate business reports and audit system user actions (`activity_service.py`, `report_service.py`).

* **Automated Database Setup**: Initializes SQLite schema (`init_db.py`) and sample seed data (`seed_data.py`) automatically.

## Project Structure

```
Pharmacy/
├── app/
│   ├── auth/               # Authentication, session handling, and permissions
│   ├── database/           # SQLite connection, schema initialization, and seed data
│   ├── services/           # Business logic (inventory, sales, purchases, reports, etc.)
│   ├── ui/
│   │   ├── views/          # Application screens (login, dashboard, sales, inventory, etc.)
│   │   ├── widgets/        # Reusable UI components (charts, data tables, dialogs, stat cards)
│   │   └── theme.py        # UI styling and theme definitions
│   └── config.py           # Application configuration settings
├── main.py                 # Application entry point
└── requirements.txt        # Python dependencies

```

## Prerequisites

* **Python**: Python 3.10 or higher recommended.

* **pip**: Python package manager.

## Installation & Setup

1. **Clone the repository**

   ```
   git clone https://github.com/AliEhab1100/Pharmacy_Managment_System.git
   cd Pharmacy_Managment_System
   
   ```

2. **Create and activate a virtual environment**

   * **Windows:**

     ```
     python -m venv venv
     venv\Scripts\activate
     
     ```

   * **macOS / Linux:**

     ```
     python3 -m venv venv
     source venv/bin/activate
     
     ```

3. **Install dependencies**

   ```
   pip install -r requirements.
   
   ```

## Running the Application

Start the application from the root directory:

```
python main.py

```

> **Note:** On first launch, the application will automatically initialize the local SQLite database (`pharmacy.db`) and populate initial seed records if configured in `app/database/`.

## License

This project is open-source and available under the [MIT License](LICENSE).