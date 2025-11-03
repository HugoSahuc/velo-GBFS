import streamlit as st
import requests
import folium
from streamlit_folium import st_folium

@st.cache_data
def load_gbfs_data(url):
    response = requests.get(url)
    response.raise_for_status()
    return response.json()

def get_feed_urls(gbfs_url):
    gbfs_data = load_gbfs_data(gbfs_url)
    feeds = gbfs_data.get("data", {}).get("fr", {}).get("feeds", [])
    station_info_url = None
    station_status_url = None
    vehicle_types_url = None
    for feed in feeds:
        if feed.get("name") == "station_information":
            station_info_url = feed.get("url")
        elif feed.get("name") == "station_status":
            station_status_url = feed.get("url")
        elif feed.get("name") == "vehicle_types":
            vehicle_types_url = feed.get("url")
    return station_info_url, station_status_url, vehicle_types_url

def load_station_data(station_info_url, station_status_url, vehicle_types_url):
    station_info = load_gbfs_data(station_info_url) if station_info_url else None
    station_status = load_gbfs_data(station_status_url) if station_status_url else None
    vehicle_types = load_gbfs_data(vehicle_types_url) if vehicle_types_url else None
    return station_info, station_status, vehicle_types

def print_city_stats(station_info, station_status, bike_type_data):
    stations = station_info.get("data", {}).get("stations", []) if station_info else []
    status_stations = station_status.get("data", {}).get("stations", []) if station_status else []

    num_stations = len(stations)
    total_bikes = 0
    total_electric = 0
    total_mechanical = 0

    for s in status_stations:
        station_id = s['station_id']
        type_counts = bike_type_data.get(station_id, {})
        for vt_id, vt_data in type_counts.items():
            count = vt_data['count']
            total_bikes += count
            if 'electric' in vt_id.lower() or 'ebike' in vt_id.lower():
                total_electric += count
            else:
                total_mechanical += count

    avg_bikes_per_station = total_bikes / num_stations if num_stations else 0
    avg_electric_per_station = total_electric / num_stations if num_stations else 0
    avg_mechanical_per_station = total_mechanical / num_stations if num_stations else 0

    stats_text = (
        f"Nombre de stations : {num_stations}\n"
        f"Nombre total de vélos disponibles : {total_bikes}\n"
        f" - vélos électriques : {total_electric}\n"
        f" - vélos mécaniques : {total_mechanical}\n"
        f"Vélos en moyenne par station : {avg_bikes_per_station:.2f}\n"
        f" - électriques par station : {avg_electric_per_station:.2f}\n"
        f" - mécaniques par station : {avg_mechanical_per_station:.2f}\n"
    )
    return stats_text

def build_map(station_info, station_status, bike_type_data, center, zoom):
    stations = station_info.get("data", {}).get("stations", []) if station_info else []
    status_stations = station_status.get("data", {}).get("stations", []) if station_status else []
    status_dict = {s['station_id']: s for s in status_stations}
    m = folium.Map(location=center, zoom_start=zoom, tiles="CartoDB positron")
    for s in stations:
        station_id = s['station_id']
        lat = s['lat']
        lon = s['lon']
        name = s.get('name', 'Inconnu')
        status = status_dict.get(station_id, {})
        bikes_available = status.get('num_bikes_available', 'N/D')

        bike_info = bike_type_data.get(station_id, {})
        total_bikes = sum(data['count'] for data in bike_info.values()) if bike_info else 0

        bike_types_html = ""
        for vt_id, data in bike_info.items():
            bike_types_html += f"{vt_id.capitalize()} : {data['count']} ({data['percent']:.1f}%)<br>"

        popup_text = (
            f"{name}<br>"
            f"Vélos disponibles : {bikes_available}<br>"
            f"{bike_types_html}"
        )

        color = 'green' if bikes_available and bikes_available > 0 else 'red'
        folium.CircleMarker(
            location=(lat, lon),
            radius=6,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.7,
            popup=popup_text
        ).add_to(m)
    return m

def compute_bike_types(station_status, vehicle_types_data):
    station_bike_counts = {}

    for s in station_status.get("data", {}).get("stations", []):
        station_id = s['station_id']
        bike_type_counts = {}
        total_bikes = 0
        for vt in s.get("vehicle_types_available", []):
            vt_id = vt['vehicle_type_id']
            count = vt['count']
            bike_type_counts[vt_id] = bike_type_counts.get(vt_id, 0) + count
            total_bikes += count
        bike_type_percent = {}
        for vt_id, count in bike_type_counts.items():
            percent = (count / total_bikes) * 100 if total_bikes else 0
            bike_type_percent[vt_id] = {'count': count, 'percent': percent}
        station_bike_counts[station_id] = bike_type_percent

    return station_bike_counts

cities = {
    "Toulouse": {
        "gbfs_url": "https://api.cyclocity.fr/contracts/toulouse/gbfs/gbfs.json",
        "center": [43.6, 1.44],
        "service_name": "VélÔToulouse"
    },
    "Lyon": {
        "gbfs_url": "https://api.cyclocity.fr/contracts/lyon/gbfs/gbfs.json",
        "center": [45.75, 4.85],
        "service_name": "Vélo'v"
    },
    "Nantes": {
        "gbfs_url": "https://api.cyclocity.fr/contracts/nantes/gbfs/gbfs.json",
        "center": [47.2184, -1.5536],
        "service_name": "Bubbl'"
    },
    "Rennes": {
        "gbfs_url": "https://eu.ftp.opendatasoft.com/star/gbfs/gbfs.json",
        "center": [48.1173, -1.6778],
        "service_name": "Le vélo STAR"
    }
}

def main():
    st.title("Carte du réseau vélos partagés (GBFS)")

    city = st.selectbox("Ville", options=list(cities.keys()), index=0)
    selected_city_data = cities[city]
    gbfs_url = selected_city_data["gbfs_url"]
    center = selected_city_data["center"]
    service_name = selected_city_data["service_name"]

    if "city" not in st.session_state or st.session_state.city != city:
        for key in ["station_info", "station_status", "vehicle_types", "bike_type_data"]:
            st.session_state.pop(key, None)
        st.session_state.city = city
        st.session_state.center = center
        st.session_state.zoom = 13

    if "station_info" not in st.session_state or "station_status" not in st.session_state or "vehicle_types" not in st.session_state:
        if gbfs_url:
            station_info_url, station_status_url, vehicle_types_url = get_feed_urls(gbfs_url)

            st.session_state.station_info, st.session_state.station_status, st.session_state.vehicle_types = load_station_data(
                station_info_url, station_status_url, vehicle_types_url
            )

            if st.session_state.station_info and st.session_state.station_status and st.session_state.vehicle_types:
                st.session_state.bike_type_data = compute_bike_types(
                    st.session_state.station_status,
                    st.session_state.vehicle_types.get("data", {}).get("vehicle_types", [])
                )
            else:
                st.session_state.bike_type_data = {}

    if gbfs_url:
        station_info = st.session_state.get("station_info")
        station_status = st.session_state.get("station_status")

        if not station_info or not station_status:
            st.error("Impossible de charger les flux GBFS nécessaires (station_information ou station_status).")
        else:
            stats = print_city_stats(
                station_info,
                station_status,
                st.session_state.bike_type_data
            )
            st.markdown(f"### Statistiques vélos à {city} - {service_name}")
            st.text(stats)
            m = build_map(
                st.session_state.station_info,
                st.session_state.station_status,
                st.session_state.bike_type_data,
                st.session_state.center,
                st.session_state.zoom
            )
            map_data = st_folium(
                m,
                width=700,
                height=500,
                center=st.session_state.center,
                zoom=st.session_state.zoom,
                key="map"
            )

            if map_data:
                if "last_center" in map_data:
                    st.session_state.center = map_data["last_center"]
                if "last_zoom" in map_data:
                    st.session_state.zoom = map_data["last_zoom"]

    if st.button("Rafraîchir les données"):
        for key in ["station_info", "station_status", "vehicle_types", "bike_type_data"]:
            st.session_state.pop(key, None)
        st.rerun()

if __name__ == "__main__":
    main()
