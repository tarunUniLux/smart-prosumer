# predict_and_integrate.py
import pandas as pd
import joblib
import numpy as np
from train_forecasts_xgb import create_features

def load_models(load_model_path='xgb_load_lu.joblib', solar_model_path='xgb_solar_lu.joblib'):
    load_m = joblib.load(load_model_path)
    solar_m = joblib.load(solar_model_path)
    return load_m, solar_m

def make_forecasts(df, load_model, solar_model, horizon=24):
    """
    Iterative forecasting for 'horizon' hours ahead using model that expects lag features.
    """
    df = df.copy()
    preds = []
    last_df = df.copy()
    for h in range(horizon):
        X = create_features(last_df).iloc[[-1]]  # features at last known time
        # If any NaNs, fill with recent values
        X = X.fillna(method='ffill').fillna(method='bfill').fillna(0.0)
        load_pred = load_model.predict(X)[0]
        solar_pred = solar_model.predict(X)[0]
        # append to last_df as new row with predicted values
        next_time = last_df.index[-1] + pd.Timedelta(hours=1)
        new_row = pd.DataFrame({'load_kwh': load_pred, 'solar_kwh': solar_pred}, index=[next_time])
        last_df = pd.concat([last_df, new_row])
        preds.append({'utc_time': next_time, 'load_kwh': load_pred, 'solar_kwh': solar_pred})
    return pd.DataFrame(preds).set_index('utc_time')

if __name__ == "__main__":
    df = pd.read_csv("luxembourg_timeseries.csv", parse_dates=['utc_time'], index_col='utc_time')
    load_m, solar_m = load_models()
    forecast_df = make_forecasts(df, load_m, solar_m, horizon=168)  # 7 day forecast
    forecast_df.to_csv('lux_forecast_7d.csv')
    print("Saved forecast to lux_forecast_7d.csv")
