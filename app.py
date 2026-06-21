import os
import requests
import pandas as pd
import streamlit as st
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv

st.title("Historical Weather Data Explorer")
st.write("This app shows historical weather data using a configured data source.")
st.write(
    "If real weather data is set up for this app, it will load automatically. "
    "If not, enable Demo Mode to see sample weather data."
)

# Load .env if it exists
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

API_KEY = os.getenv("OPENWEATHER_API_KEY", "").strip()
CITY = st.sidebar.text_input("City", "London")
COUNTRY_CODE = st.sidebar.text_input("Country Code", "uk")
DAYS = st.sidebar.slider("Days of history (1–5)", min_value=1, max_value=5, value=3)

# Demo mode toggle
use_demo = st.sidebar.checkbox("Use Demo Mode (sample data)", value=False)
if use_demo:
    st.sidebar.info("Demo mode enabled — using sample weather data.")

if API_KEY:
    st.sidebar.success("Real weather data is configured for this app.")
else:
    st.sidebar.warning(
        "Real weather data is not configured. Enable Demo Mode to see sample data."
    )

if not API_KEY and not use_demo:
    st.error(
        "Real weather data could not be loaded. Please enable Demo Mode to view sample weather data."
    )
    st.stop()

# show masked key info without revealing the full secret
if API_KEY:
    masked = API_KEY[:4] + "..." + API_KEY[-4:]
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

@st.cache_data
def geocode_city(city, country_code, api_key):
    url = (
        f"https://api.openweathermap.org/geo/1.0/direct?"
        f"q={city},{country_code}&limit=1&appid={api_key}"
    )
    response = requests.get(url)
    try:
        data = response.json()
    except ValueError:
        return None, "Unable to parse geocoding response."

    if response.status_code != 200:
        return None, f"OpenWeather geocoding error {response.status_code}."

    if not isinstance(data, list) or len(data) == 0:
        return None, "City not found. Check the city name and country code."

    location = data[0]
    if location.get("lat") is None or location.get("lon") is None:
        return None, "Location coordinates were missing from the geocoding response."

    return location, None

@st.cache_data
def check_current_weather(lat, lon, api_key):
    """Validate the API key with the current weather lat/lon endpoint."""
    url = (
        f"https://api.openweathermap.org/data/2.5/weather?"
        f"lat={lat}&lon={lon}&appid={api_key}&units=metric"
    )
    response = requests.get(url)
    try:
        data = response.json()
    except ValueError:
        data = {"_raw": response.text}

    return response.status_code, data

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

def summarize_weather(df):
    """Return a short conclusion about the weather from the sample data."""
    if df.empty:
        return "No weather data available to summarize."

    # Use the latest day in the dataset for the summary
    latest_day = df.index.date[-1]
    day_df = df[df.index.date == latest_day]
    if day_df.empty:
        return "Could not determine a daily summary from the weather data."

    avg_temp = day_df["temp"].mean()
    avg_humidity = day_df["humidity"].mean()
    avg_clouds = day_df["clouds"].mean()
    rain_count = day_df[day_df["weather_main"].str.contains("Rain", na=False)].shape[0]
    snow_count = day_df[day_df["weather_main"].str.contains("Snow", na=False)].shape[0]
    sunny_count = day_df[day_df["weather_main"].str.contains("Clear", na=False)].shape[0]

    conclusions = []
    if rain_count > 0:
        conclusions.append("It looks like rain is likely today.")
    elif snow_count > 0:
        conclusions.append("Snow is possible today.")
    elif sunny_count / max(1, len(day_df)) > 0.5:
        conclusions.append("Today appears mostly sunny.")
    elif avg_clouds > 60:
        conclusions.append("Expect cloudy conditions today.")
    else:
        conclusions.append("The day looks mixed with some sun and clouds.")

    if avg_temp >= 25:
        conclusions.append("Temperatures feel warm to hot.")
    elif avg_temp >= 18:
        conclusions.append("Temperatures feel mild and comfortable.")
    else:
        conclusions.append("Temperatures feel cool.")

    if avg_humidity >= 80:
        conclusions.append("Humidity is high, so it may feel muggy.")
    elif avg_humidity < 40:
        conclusions.append("Humidity is low, so the air should feel dry.")

    return " ".join(conclusions)

# If using demo mode, load sample data
if use_demo:
    weather_df = load_demo_data()
else:
    location, error = geocode_city(CITY, COUNTRY_CODE, API_KEY)
    if error:
        if use_demo:
            st.warning("API key lookup failed, but Demo Mode is enabled. Loading sample data instead.")
            weather_df = load_demo_data()
        else:
            st.error(
                f"{error} \n\nIf you want to use sample data instead, enable Demo Mode in the sidebar."
            )
            st.stop()
    else:
        latitude = location["lat"]
        longitude = location["lon"]
        st.sidebar.success(f"City found: {location.get('name', CITY)}")
        st.sidebar.write(f"Coordinates: {latitude:.4f}, {longitude:.4f}")

        status_code, test_data = check_current_weather(latitude, longitude, API_KEY)
        if status_code == 200:
            st.sidebar.success("Verified API key with current weather (lat/lon) endpoint.")
        else:
            st.sidebar.warning(f"Current weather key validation returned {status_code}.")
            with st.sidebar.expander("Current weather response"):
                st.write(test_data)
            if status_code == 401:
                st.error("API key invalid (401) with current weather endpoint. Please verify your OpenWeather API key.")
                st.stop()

        weather_df = get_historical_weather(latitude, longitude, API_KEY, start_date, end_date)

# At this point, weather_df is already set from either demo mode or the real API lookup.
if not weather_df.empty:
    if use_demo:
        summary_text = summarize_weather(weather_df)
        st.markdown("### Demo Summary")
        st.write(summary_text)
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
