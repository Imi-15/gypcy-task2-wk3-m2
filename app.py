import requests
import pandas as pd
import streamlit as st
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv
import os

# Load environment variables from .env
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

# Read and normalize API key (strip accidental whitespace)
API_KEY = (os.getenv("OPENWEATHER_API_KEY") or "").strip()
CITY = st.sidebar.text_input("City", "London")
COUNTRY_CODE = st.sidebar.text_input("Country Code", "uk")
LATITUDE = st.sidebar.number_input("Latitude", value=51.5074, format="%.6f")
LONGITUDE = st.sidebar.number_input("Longitude", value=0.1278, format="%.6f")
DAYS = st.sidebar.slider("Days of history", min_value=1, max_value=5, value=3)

st.title("Historical Weather Data Explorer")
st.write("This app fetches hourly historical weather data from OpenWeatherMap using the One Call API.")

# Demo mode toggle
use_demo = st.sidebar.checkbox("Use Demo Mode (sample data)", value=False)
if use_demo:
    st.sidebar.info("Demo mode enabled — using sample weather data.")

if not API_KEY and not use_demo:
    st.error("OPENWEATHER_API_KEY is not set. Add it to the .env file before running, or enable Demo Mode.")
    st.stop()

# show masked key info for debugging (never print full key)
if API_KEY:
    masked = API_KEY[:4] + "..." + API_KEY[-4:] if API_KEY else "(none)"
    st.sidebar.write("API key: " + masked)

end_date = datetime.now() - timedelta(days=1)
start_date = end_date - timedelta(days=DAYS - 1)

@st.cache_data
def load_demo_data():
    """Load sample weather data from CSV."""
    sample_path = Path(__file__).parent / "sample_weather_data.csv"
    if sample_path.exists():
        df = pd.read_csv(sample_path)
        df["dt_iso"] = pd.to_datetime(df["dt_iso"])
        df.set_index("dt_iso", inplace=True)
        df.sort_index(inplace=True)
        return df
    return pd.DataFrame()

# If using demo mode, load sample data
if use_demo:
    weather_df = load_demo_data()
else:
    # Quick API key health check using current weather endpoint
    test_url = f"https://api.openweathermap.org/data/2.5/weather?q={CITY},{COUNTRY_CODE}&appid={API_KEY}"
    test_resp = requests.get(test_url)
    try:
        test_data = test_resp.json()
    except ValueError:
        test_data = {"_raw": test_resp.text}

    if test_resp.status_code == 200:
        st.sidebar.success("API key validated (current weather endpoint OK).")
    else:
        st.sidebar.warning(f"Key test status: {test_resp.status_code}")
        with st.sidebar.expander("Key test response"):
            st.write(test_data)
        if test_resp.status_code == 401:
            st.error("API key invalid (401). Enable Demo Mode to test the app with sample data.")
            st.stop()

@st.cache_data

def get_historical_weather(lat, lon, api_key, start_date, end_date):
    all_data = []
    current_date = start_date

    while current_date <= end_date:
        timestamp = int(current_date.timestamp())
        url = (
            f"https://api.openweathermap.org/data/2.5/onecall/timemachine?"
            f"lat={lat}&lon={lon}&dt={timestamp}&appid={api_key}&units=metric"
        )
        response = requests.get(url)
        try:
            data = response.json()
        except ValueError:
            data = {"_raw": response.text}

        if response.status_code == 200 and "hourly" in data:
            for hourly_record in data["hourly"]:
                all_data.append({
                    "dt": hourly_record["dt"],
                    "temp": hourly_record.get("temp"),
                    "feels_like": hourly_record.get("feels_like"),
                    "pressure": hourly_record.get("pressure"),
                    "humidity": hourly_record.get("humidity"),
                    "dew_point": hourly_record.get("dew_point"),
                    "uvi": hourly_record.get("uvi"),
                    "clouds": hourly_record.get("clouds"),
                    "visibility": hourly_record.get("visibility"),
                    "wind_speed": hourly_record.get("wind_speed"),
                    "wind_deg": hourly_record.get("wind_deg"),
                    "weather_main": hourly_record["weather"][0]["main"] if hourly_record.get("weather") else None,
                    "weather_description": hourly_record["weather"][0]["description"] if hourly_record.get("weather") else None,
                })
        elif response.status_code != 200:
            # show details but continue trying other dates
            st.warning(f"Error ({response.status_code}) fetching data for {current_date.date()}: {data.get('message', 'Unknown error')}")
            with st.expander(f"Response detail for {current_date.date()}"):
                st.write(data)
            current_date += timedelta(days=1)
            continue
        else:
            st.warning(f"No hourly data for {current_date.date()}.")

        current_date += timedelta(days=1)

    return pd.DataFrame(all_data)

# Fetch data based on mode
if not use_demo:
    weather_df = get_historical_weather(LATITUDE, LONGITUDE, API_KEY, start_date, end_date)

if not weather_df.empty:
    # Ensure dt_iso is in datetime format and set as index (for demo mode)
    if "dt_iso" in weather_df.columns:
        weather_df["dt_iso"] = pd.to_datetime(weather_df["dt_iso"])
        weather_df.set_index("dt_iso", inplace=True)
    elif "dt" in weather_df.columns and weather_df.index.name != "dt_iso":
        weather_df["dt_iso"] = pd.to_datetime(weather_df["dt"], unit="s")
        weather_df.set_index("dt_iso", inplace=True)
    
    weather_df.sort_index(inplace=True)

    st.subheader("Weather Data")
    st.dataframe(weather_df)
    st.subheader("Summary Statistics")
    st.write(weather_df.describe())
    
    # Chart with numeric columns only
    numeric_cols = [col for col in weather_df.columns if weather_df[col].dtype in ["float64", "int64"]]
    if numeric_cols:
        chart_cols = [col for col in numeric_cols if col in ["temp", "feels_like", "humidity"]]
        if chart_cols:
            st.line_chart(weather_df[chart_cols])
else:
    st.error("Could not retrieve weather data. Please check your API key and coordinates.")
