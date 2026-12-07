# API Data Pipeline

A Python-based data automation tool that retrieves data from REST APIs, processes JSON responses, validates records, removes duplicates, and exports structured datasets to CSV and Excel.

## Overview

Many businesses regularly retrieve information from external services and manually transfer it into spreadsheets.

This project automates that workflow.

The pipeline connects to an API, retrieves records, extracts selected fields, checks data quality, processes the results using Pandas, and generates CSV and Excel reports.

## Features

- HTTP GET requests using Requests
- Configurable API URL and query parameters
- HTTP status validation
- Automatic retries for temporary server and connection errors
- JSON response parsing
- Configurable field selection
- Missing-value detection
- Duplicate record removal
- Data processing with Pandas
- CSV and Excel export
- Processing statistics
- Logging to file and console
- Automated tests with Pytest

## Technology Stack

| Technology | Purpose                   |
| ---------- | ------------------------- |
| Python     | Main programming language |
| Requests   | API communication         |
| Pandas     | Data processing           |
| OpenPyXL   | Excel export              |
| JSON       | Data format               |
| Logging    | Execution monitoring      |
| Pytest     | Automated testing         |

## Project Structure

```text
02_api_data_pipeline/
├── src/
│   ├── config.py
│   ├── api_client.py
│   ├── processor.py
│   ├── exporter.py
│   ├── logging_config.py
│   └── main.py
├── tests/
├── output/
│   ├── api_data.csv
│   └── api_data.xlsx
├── logs/
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation

Clone the repository:

```bash
git clone https://github.com/m0ney0nline7arn-afk/api-data-pipeline.git
cd api-data-pipeline
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

Edit `src/config.py`:

```python
API_URL = "https://jsonplaceholder.typicode.com/posts"

REQUEST_PARAMS = {}

REQUEST_TIMEOUT = 15
MAX_RETRIES = 3

SELECTED_FIELDS = [
    "id",
    "userId",
    "title",
    "body",
]
```

You can change the API endpoint, query parameters, timeout, retry limit, and selected fields.

## Usage

Run the pipeline:

```bash
python -m src.main
```

The program will:

1. Send a GET request to the API.
2. Retrieve JSON data.
3. Validate the response.
4. Extract selected fields.
5. Detect missing values.
6. Remove duplicate records.
7. Process the dataset using Pandas.
8. Export CSV and Excel files.
9. Generate processing statistics.
10. Write execution logs.

## Output

Generated files:

- `output/api_data.csv`
- `output/api_data.xlsx`
- `logs/pipeline.log`

## Example Statistics

| Metric             | Example result |
| ------------------ | -------------: |
| Records received   |            100 |
| Records processed  |            100 |
| Duplicates removed |              0 |
| Missing values     |              0 |

## Testing

Run automated tests:

```bash
pytest -v
```

Current test coverage includes API requests, HTTP errors, invalid responses, data processing, duplicate removal, missing values, empty input, and file exports.

**Latest test result: 8 passed.**

## Example API

This project uses [JSONPlaceholder](https://jsonplaceholder.typicode.com/) as a public test API.

## License

This project is licensed under the MIT License. See the [License](License) file for details.
