Personal Finance Tracker

A web-based application for managing personal finances. Users can organise financial accounts, record income and expenses, manage budgets, monitor spending and review financial reports.

Project Information
Item	Details
Project	Personal Finance Tracker
Student	Liliana Maricela Uchupaille Japa
Group Number	M636i
Project Type	Individual Software Engineering Project
Application	Web application
Backend	Python / Flask
Frontend	HTML, CSS
Database	SQLite
Testing	pytest
Version Control	Git / GitHub

1. Project Overview
The Personal Finance Tracker is a web application designed to help individuals manage their financial activities in one place.
Users can create financial accounts, record income and expenses, organise transactions into categories, establish monthly budgets and review financial information through a dashboard and reports.
The application supports multiple currencies. Financial amounts are kept separate by currency, and automatic exchange-rate conversion is not included.
The project was developed as part of an individual Software Engineering Project, covering requirements engineering, analysis and design, implementation, testing and requirements traceability.

2. Main Features
User Authentication
•	User registration.
•	Login and logout.
•	Password hashing.
•	Session-based access control.
•	Protection of authenticated application routes.
Financial Account Management
•	Create financial accounts.
•	Edit account information.
•	Activate and deactivate accounts.
•	Associate accounts with currencies.
•	Manage multiple financial accounts.
Transaction Management
•	Record income.
•	Record expenses.
•	Assign transactions to accounts and categories.
•	Add transaction dates and descriptions.
•	Edit and delete transactions.
•	Filter transactions by type and date.
•	Validate transaction amounts and input data.
Category Management
•	Organise financial activities into income and expense categories.
•	Use categories when recording transactions.
•	Apply category validation to financial records.
Budget Management
•	Create monthly budgets.
•	Associate budgets with expense categories and currencies.
•	Monitor expenditure against budget limits.
•	Display remaining budget amounts and expenditure percentages.
•	Identify budget warnings when expenditure reaches 80% of the limit.
Dashboard and Reports
•	View financial information through a dashboard.
•	Review income and expenses.
•	View financial reports.
•	Filter reports by date range.
•	Review financial information separately by currency.
Data Export
•	Export transaction records in CSV format.

3. Technology Stack
Technology	Purpose
Python	Application programming language
Flask	Web application framework
SQLite	Relational database
HTML	Web page structure
CSS	User interface styling
Flask-WTF	CSRF protection
Werkzeug Security	Password hashing and verification
pytest	Automated testing
pytest-cov	Test coverage measurement
Git	Version control
GitHub	Remote source code repository

4. Project Structure
The main project structure is:
personal-finance-tracker/
│
├── src/
│   ├── app.py
│   ├── database.py
│   │
│   ├── static/
│   │   └── style.css
│   │
│   └── templates/
│       ├── accounts.html
│       ├── base.html
│       ├── budgets.html
│       ├── categories.html
│       ├── edit_account.html
│       ├── edit_transaction.html
│       ├── index.html
│       ├── login.html
│       ├── register.html
│       ├── reports.html
│       └── transactions.html
│
├── tests/
│   ├── test_app.py
│   ├── test_app_extended.py
│   └── test_database.py
│
├── .gitignore
├── requirements.txt
└── README.md
The src directory contains the application and database logic. HTML templates and CSS provide the presentation layer. The tests directory contains automated application and database tests.
The docs directory should also be included in the final submission to store the project deliverables and supporting documentation.

5. Requirements
Software Requirements
•	Python 3.15.2 (development and testing environment).
•	Git.
•	A code editor such as Visual Studio Code.
•	A web browser.
•	PowerShell or another command-line terminal.
Python Dependencies
The project dependencies are listed in requirements.txt.
They can be installed using:
python -m pip install -r requirements.txt

6. Installation and Setup
Follow these steps to run the application on a local Windows computer.
Step 1: Clone the repository
git clone https://github.com/LilianaECAZ/personal-finance-tracker.git
Step 2: Open the project directory
cd personal-finance-tracker
Step 3: Create a virtual environment
python -m venv .venv
Step 4: Activate the virtual environment
.\.venv\Scripts\Activate.ps1
If PowerShell prevents script execution, use the following command for the current terminal session:
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
Then activate the environment again.
Step 5: Install dependencies
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Step 6: Configure the application secret key
For local development, set a secret key in PowerShell:
$env:SECRET_KEY = "replace-with-a-random-secret-key"
Do not use a development secret key for a production deployment. Never commit secret keys or passwords to GitHub.

7. Running the Application
After completing the installation steps, start the Flask development server:
python -m flask --app src.app run
The application will normally be available at:
http://127.0.0.1:5000
Open this address in a web browser.
The SQLite database schema is initialised by the application when it starts. Register an account through the registration page before using the financial management features.
To stop the development server, press:
CTRL + C

8. Database
SQLite is used to store the application's financial information.
The database supports the following main entities:
•	Users
•	Financial accounts
•	Categories
•	Transactions
•	Budgets
The database implementation includes relational constraints and user ownership checks to help maintain data integrity and protect individual users' financial records.
The application supports multiple currencies without automatic conversion. Financial calculations and budget comparisons must use the relevant currency context.
Important: The database file contains application data. It should not be committed to the public GitHub repository.

9. Running Automated Tests
The project uses pytest for automated testing.
To execute the complete test suite:
python -m pytest
To execute the tests with code coverage:
python -m pytest --cov=src --cov-report=term-missing
Test Organisation
Test file	Main testing responsibilities
tests/test_app.py	Application routes, financial operations, accounts, budgets, reports and CSV export
tests/test_app_extended.py	Authentication, editing, deletion, filtering and additional validation
tests/test_database.py	Database initialisation, database operations and integrity constraints
Latest Reported Test Results
The latest reported test execution produced:
Metric	Result
Tests collected	59
Tests passed	59
Tests failed	0
Application coverage	77%
Database coverage	84%
Overall statement coverage	78%
These results correspond to the development test execution on 1 December 2026.

10. Multi-Currency Behaviour
The application supports multiple currencies, such as AZN, USD and EUR.
Financial amounts are handled separately by currency. The application does not automatically convert amounts using exchange rates.
For example:
AZN: 500.00
USD: 150.00
EUR: 200.00
These values must remain separate rather than being combined into a single total.

11. Security Considerations
The application includes several security measures:
•	Password hashing using Werkzeug security functions.
•	Session-based authentication.
•	Access restrictions for authenticated routes.
•	User-scoped database queries.
•	CSRF protection using Flask-WTF.
•	Parameterised SQL queries for database operations.
•	HTTP-only and SameSite session cookie settings.
For production deployment, a secure secret key and HTTPS configuration are required.

12. Current Scope and Limitations
The current application focuses on individual financial management.
The following capabilities are outside the implemented scope:
•	Automatic currency conversion and exchange-rate API integration.
•	Bank account integrations.
•	Investment portfolio management.
•	Recurring transaction automation.
•	Shared financial accounts.
•	Automatic bank statement imports.
These limitations reflect the project's defined scope and available development time.

13. Future Improvements
Potential future enhancements include:
•	Recurring transaction automation.
•	Additional financial charts and visual analytics.
•	Improved budget notifications.
•	Additional reporting and export formats.
•	Automated backup and recovery.
•	Performance and security testing.
•	Deployment to a production hosting environment.

14. Version Control
The source code is maintained using Git and hosted on GitHub.
GitHub Repository:
https://github.com/LilianaECAZ/personal-finance-tracker
To obtain the latest version:
git pull origin main
To review the latest commit:
git log -1 --oneline

15. Academic Project Documentation
The project follows the Software Engineering Project lifecycle.
The supporting documentation is organised into the following deliverables:

Deliverable	Description
A	Requirements Specification
B	Analysis and Design Models
C	Test Plan and Test Report
D	Requirements Traceability Matrix
E	Software Implementation
F	Project Process Evidence
G	Individual Reflection

The final documentation and diagrams are stored in the project's docs directory.


Personal Finance Tracker — Individual Software Engineering Project
Developed using Python, Flask, SQLite and pytest.

