
from flask import Flask, render_template



from backend.pipelines.raw_extraction.congress_trades_fct import run_congress_trades_fct
from backend.services.bq_laods import get_etf_top_holdings, get_mfs_top_holdings, get_stock_industries, get_stock_top_holdings

app = Flask(__name__)

@app.route('/')
@app.route('/home')
def landing_page():
    stock_top_holdings = get_stock_top_holdings()
    stock_industries=get_stock_industries()
    etf_holdings = get_etf_top_holdings()
    mfs_holdings = get_mfs_top_holdings()
    return render_template(
        'landing_style.html',
        stock_top_holdings=stock_top_holdings,
        stock_industries=stock_industries,
        etf_holdings=etf_holdings,
        mfs_holdings=mfs_holdings
    )



# def analyze_page():
#     your_assets_dictionary= {
#         "EEM":.276,
#         "SPY": .256,
#         "XLK": .24,
#         "MOAT": .228
#     }
# 
#     # Get congress exposure per asset type
#     your_exposure_dict = get_ticker_data(your_assets_dictionary)
#     # congress_equities_exposure_dict = get_ticker_data_equities()
#     sectors = transform_sector_data(
#         category="sector", 
#         data_dict=your_exposure_dict, 
#         # congress_mfs=congress_mfs_exposure_dict,
#         congress_etfs=congress_etfs_exposure_dict,
#         # congress_equities=congress_equities_exposure_dict,
#     )
# 
#     # holddings data
#     your_holdings = get_top_holdings_data(your_assets_dictionary)
#     congress_etf_holdings = get_top_holdings_data(congress_etfs_dictioanry)
# 
#     # assets class data
#     # exposure_class = get_asset_classes(your_assets_dictionary)
#     # asset_classes = transform_sector_data(data_dict=exposure_class, category="asset_class")
# 
#     return render_template(
#         'analyze_etfs.html', 
#         sectors=sectors, 
#         holdings=your_holdings, 
#         congress_etf_holdings=congress_etf_holdings, 
#         #asset_classes=asset_classes
#     )

@app.route('/run-congress-trades', methods=['POST'])
def update_congress_trades_fct():
    run_congress_trades_fct()
    return None

if __name__ =="__main__":
    app.run(host="0.0.0.0", port="8080")