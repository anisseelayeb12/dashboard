import streamlit as st
import pandas as pd
import plotly.express as px
import requests

# Configuration de la page
st.set_page_config(
    page_title="Vélib' Métropole - Temps Réel",
    page_icon="🚲",
    layout="wide"
)

# --- 1. CHARGEMENT DES DONNÉES (API OPEN DATA PARIS) ---

@st.cache_data(ttl=60)
def load_velib_data():
    """
    Récupère les données temps réel des stations Vélib' via l'API OpenData Paris.
    Cette API est publique, gratuite et très stable (SLA élevé).
    """
    # URL de l'API v2.1 (limitée à 100 enregistrements pour la fluidité de la démo)
    url = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/velib-disponibilite-en-temps-reel/records?limit=100"
   
    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
       
        # L'API renvoie une liste de résultats sous la clé 'results'
        results = data.get('results', [])
       
        # On normalise le JSON en DataFrame
        df = pd.json_normalize(results)
        return df
       
    except Exception as e:
        st.error(f"Erreur de connexion à l'API Vélib' : {e}")
        return pd.DataFrame()

def process_data(df):
    """
    Nettoie et prépare les données pour l'analyse.
    """
    if df.empty:
        return df

    # Sélection et renommage des colonnes pertinentes
    # Les noms de champs dépendent du schéma OpenDataSoft
    cols_to_keep = {
        'name': 'Station',
        'capacity': 'Capacité_Totale',
        'numbikesavailable': 'Vélos_Dispo',
        'numdocksavailable': 'Bornes_Libres',
        'ebike': 'Vélos_Elec',
        'mechanical': 'Vélos_Méca',
        'coordonnees_geo.lon': 'lon',  # Nécessaire pour st.map
        'coordonnees_geo.lat': 'lat',  # Nécessaire pour st.map
        'nom_arrondissement_communes': 'Commune'
    }
   
    # On filtre uniquement les colonnes qui existent vraiment dans le retour API
    existing_cols = [c for c in cols_to_keep.keys() if c in df.columns]
    df = df[existing_cols].rename(columns=cols_to_keep)
   
    # Calcul du taux de remplissage (%)
    # On évite la division par zéro
    df['Taux_Remplissage'] = df.apply(
        lambda x: (x['Vélos_Dispo'] / x['Capacité_Totale'] * 100) if x['Capacité_Totale'] > 0 else 0,
        axis=1
    )
   
    return df

# --- 2. INTERFACE UTILISATEUR ---

def main():
    st.title("🚲 Monitor Vélib' Métropole - Temps Réel")
    st.markdown("""
    Ce tableau de bord consomme l'API officielle **Open Data Paris**.  
    Il permet d'analyser la disponibilité des vélos en temps réel.
    """)
    st.markdown("---")

    # Bouton de rafraîchissement
    if st.button("🔄 Actualiser les données"):
        st.cache_data.clear()

    # Chargement
    with st.spinner('Connexion à OpenData Paris...'):
        raw_df = load_velib_data()
        df = process_data(raw_df)

    if df.empty:
        st.warning("Aucune donnée récupérée. L'API est peut-être inaccessible momentanément.")
        return

    # --- KPI (Indicateurs Clés) ---
    col1, col2, col3, col4 = st.columns(4)
   
    total_velos = df['Vélos_Dispo'].sum()
    total_elec = df['Vélos_Elec'].sum() if 'Vélos_Elec' in df.columns else 0
    stations_vides = df[df['Vélos_Dispo'] == 0].shape[0]
    stations_pleines = df[df['Bornes_Libres'] == 0].shape[0]

    col1.metric("Vélos Disponibles (Échantillon)", total_velos)
    col2.metric("Dont Électriques ⚡", total_elec)
    col3.metric("Stations Vides ❌", stations_vides, delta_color="inverse")
    col4.metric("Stations Pleines ⚠️", stations_pleines, delta_color="inverse")

    st.markdown("---")

    # --- Filtres ---
    st.sidebar.header("Filtres")
   
    # Filtre Commune
    if 'Commune' in df.columns:
        communes = sorted(df['Commune'].dropna().unique())
        selected_commune = st.sidebar.selectbox("Filtrer par Commune / Arrondissement", ["Toutes"] + communes)
       
        if selected_commune != "Toutes":
            df = df[df['Commune'] == selected_commune]

    # --- Onglets Visualisation ---
    tab1, tab2, tab3 = st.tabs(["🗺️ Carte", "📊 Analyse & Jauges", "📄 Données Brutes"])

    with tab1:
        st.subheader("Localisation des stations")
        # Streamlit gère nativement les cartes si les colonnes 'lat' et 'lon' existent
        # On ajoute la taille des points selon le nombre de vélos dispo
        if not df.empty:
            st.map(df, latitude='lat', longitude='lon', size='Vélos_Dispo', color='#00AA00')
        else:
            st.info("Pas de données géographiques disponibles pour cette sélection.")

    with tab2:
        col_g1, col_g2 = st.columns(2)
       
        with col_g1:
            st.subheader("Top 10 Stations les mieux approvisionnées")
            top_stations = df.nlargest(10, 'Vélos_Dispo')
           
            fig_bar = px.bar(
                top_stations,
                x='Vélos_Dispo',
                y='Station',
                orientation='h',
                title="Nombre de vélos disponibles",
                color='Vélos_Dispo',
                color_continuous_scale='Viridis'
            )
            fig_bar.update_layout(yaxis={'categoryorder':'total ascending'})
            st.plotly_chart(fig_bar, use_container_width=True)
           
        with col_g2:
            st.subheader("Répartition Élec vs Méca")
            # Somme globale pour le pie chart
            if 'Vélos_Méca' in df.columns and 'Vélos_Elec' in df.columns:
                total_meca = df['Vélos_Méca'].sum()
                total_elec = df['Vélos_Elec'].sum()
               
                df_pie = pd.DataFrame({
                    'Type': ['Mécanique', 'Électrique'],
                    'Nombre': [total_meca, total_elec]
                })
               
                fig_pie = px.pie(
                    df_pie,
                    values='Nombre',
                    names='Type',
                    title="Proportion du parc (sur l'échantillon)",
                    color_discrete_sequence=['#3498db', '#f1c40f'] # Bleu et Jaune
                )
                st.plotly_chart(fig_pie, use_container_width=True)

    with tab3:
        st.subheader("Données détaillées")
        st.dataframe(df, use_container_width=True)

if __name__ == "__main__":
    main()