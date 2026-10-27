
# Porygon Asset Manager

# Summary


## Objective

Porygon Asset Manager is a lightweight application, containerized with Docker, that provides actionable insights and summaries of your financial data. It helps you understand and optimize your portfolio diversification based on your input. Key analyses include:
1. How balanced your assets are across industries
2. How balanced your assets are across companies
3. How balanced your assets are across regions
4. How balanced you are in terms of risk (small cap and large cap)


## Recommendation
The API provides personalized recommendations for your next purchase, helping you maintain a diversified portfolio and manage risk effectively.

The idea here is to optimize for Kevin O'Learly's core portfolio rules:
1. No more than 5% per name (stock)
2. No more than 20% in any sector. 
3. Asset type proportions: 
    - 50-60% Dividend paying equities
	- 20% Fixed income
	- 10-15% alternative assests
	- 5-10% cash/equivalents
4. Geographic diversification:
    - 60% North America (U.S. + Canada)
	- 20% Europe
	- 10-15% Emerging Markets



## Features
- Portfolio diversification analysis (industry, company, region, risk)
- Personalized investment recommendations
- RESTful API for easy integration
- Containerized deployment with Docker
- Fast and lightweight with FastAPI

## Tech Stack
- Python 3.10+
- FastAPI
- Docker
- (Optional) Pandas, NumPy for data analysis

## Getting Started
1. Clone the repository:
	 ```bash
	 git clone https://github.com/AnaPrec07/porygon-asset-manager.git
	 cd porygon-asset-manager
	 ```
2. Build and run with Docker:
	 ```bash
	 docker build -t porygon-asset-manager .
	 docker run -p 8000:8000 porygon-asset-manager
	 ```
3. Access the API at [http://localhost:8000/docs](http://localhost:8000/docs) for interactive documentation.

## API Endpoints
- `POST /analyze` — Analyze your portfolio and get diversification summary
- `POST /recommend` — Get personalized investment recommendations

## Sample Request/Response
**Request:**
```json
{
	"assets": [
		{"name": "AAPL", "industry": "Tech", "region": "US", "value": 10000, "cap": "large"},
		{"name": "TSLA", "industry": "Auto", "region": "US", "value": 5000, "cap": "large"}
	]
}
```
**Response:**
```json
{
	"industry_balance": "Moderate",
	"company_balance": "Low",
	"region_balance": "US-heavy",
	"risk_balance": "Large cap only",
	"recommendation": "Consider adding small cap stocks from non-US regions."
}
```

## Contributing
Contributions are welcome! Please open issues or submit pull requests for improvements.

## License
MIT License. See LICENSE file for details.

## Contact
For questions or support, contact [AnaPrec07](https://github.com/AnaPrec07).
## Finance Dashboard
A separate personal-finance dashboard (Databricks + AWS + Bedrock AI) lives in [`finance_dashboard/`](finance_dashboard/README.md).
