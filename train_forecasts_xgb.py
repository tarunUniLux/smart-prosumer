import pandas as pd
import numpy as np
import joblib
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import mean_absolute_error, mean_squared_error
import xgboost as xgb
import warnings
warnings.filterwarnings("ignore")

def create_features(df):
    X = pd.DataFrame(index=df.index)
    X['hour'] = df.index.hour
    X['dow'] = df.index.dayofweek
    X['month'] = df.index.month

    for lag in [1, 24, 168]:
        X[f'load_lag_{lag}'] = df['load_kwh'].shift(lag)
        X[f'solar_lag_{lag}'] = df['solar_kwh'].shift(lag)

    X['load_roll24_mean'] = df['load_kwh'].rolling(24).mean().shift(1)
    X['solar_roll24_mean'] = df['solar_kwh'].rolling(24).mean().shift(1)

    return X


def train_model(df, target_col='load_kwh', model_out='xgb_model.joblib'):
    df = df.copy().dropna()

    X = create_features(df).loc[df.index]
    y = df[target_col]

    data = pd.concat([X, y], axis=1).dropna()
    X = data.drop(columns=[target_col])
    y = data[target_col]

    tscv = TimeSeriesSplit(n_splits=5)
    maes, rmses = [], []

    for train_idx, test_idx in tscv.split(X):
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]

        model = xgb.XGBRegressor(
            n_estimators=300,
            learning_rate=0.05,
            max_depth=6,
            n_jobs=4,
            random_state=0
        )

        # universal safe call — NO early stopping
        model.fit(X_train, y_train)

        y_pred = model.predict(X_test)
        maes.append(mean_absolute_error(y_test, y_pred))
        rmses.append(np.sqrt(mean_squared_error(y_test, y_pred)))

    print(f"{target_col}: MAE={np.mean(maes):.2f}, RMSE={np.mean(rmses):.2f}")

    # Final model trained on all data
    final_model = xgb.XGBRegressor(
        n_estimators=400,
        learning_rate=0.03,
        max_depth=6,
        n_jobs=4,
        random_state=0
    )
    final_model.fit(X, y)

    joblib.dump(final_model, model_out)
    print(f"Saved model to {model_out}")

    return final_model


if __name__ == "__main__":
    df = pd.read_csv("luxembourg_timeseries.csv",
                     parse_dates=['utc_time'],
                     index_col='utc_time')

    df = df[['load_kwh', 'solar_kwh']].fillna(method='ffill')

    train_model(df, target_col='load_kwh', model_out='xgb_load_lu.joblib')
    train_model(df, target_col='solar_kwh', model_out='xgb_solar_lu.joblib')
