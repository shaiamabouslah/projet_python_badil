import streamlit as st
from neo4j.exceptions import ServiceUnavailable

from badil import service

TIERS = {
    "green": ("Vert", "Le pharmacien peut le délivrer directement", "#1f7a4d"),
    "yellow": ("Jaune", "À faire valider par le pharmacien", "#a77a00"),
    "orange": ("Orange", "À faire valider par le médecin", "#c2561a"),
    "red": ("Rouge", "Aucun substitut sûr", "#b3261e"),
}
VALIDATION = {"pharmacist": "pharmacien", "doctor": "médecin"}
SECTIONS = {label: key for key, label in service.SECTION_LABELS.items()}

st.set_page_config(page_title="Badil", layout="centered")

st.markdown(
    """
    <style>
    .block-container { padding-top: 2.5rem; max-width: 860px; }
    h1 { letter-spacing: -0.5px; }
    [data-testid="stTab"] { font-weight: 600; }
    .tier-pill {
        display: inline-block; padding: 4px 14px; border-radius: 999px;
        font-weight: 700; font-size: 0.9rem; color: #fff; margin: 4px 0 8px 0;
    }
    .tier-meaning { font-size: 0.9rem; opacity: 0.85; margin-bottom: 8px; }
    .substitute-card {
        border: 1px solid rgba(127,127,127,.35); border-radius: 10px;
        padding: 10px 16px; margin: 8px 0; background: rgba(31,122,77,.06);
    }
    .substitute-card b { font-size: 1.15rem; }
    
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner="Chargement des index et connexion à la base...")
def warm() -> bool:
    service.warm_up()
    return True


def ready() -> None:
    try:
        warm()
    except ServiceUnavailable:
        st.error("La base Neo4j est injoignable. Si l'instance AuraDB est en pause, relancez-la depuis la console "
                 "Neo4j, puis rechargez la page.")
        st.stop()


def tier_badge(tier: str | None, validation: str | None = None) -> None:
    if tier not in TIERS:
        return
    name, meaning, color = TIERS[tier]
    if tier != "red" and validation in VALIDATION:
        meaning = f"À faire valider par le {VALIDATION[validation]}"
    st.markdown(
        f"<div class='tier-pill' style='background:{color}'>{name}</div>"
        f"<div class='tier-meaning'>{meaning}</div>",
        unsafe_allow_html=True,
    )


def citations(items: list[dict] | None) -> None:
    if not items:
        return
    with st.expander("Sources"):
        for c in items:
            line = f"- **{c['source']}**" + (f", {c['date']}" if c.get("date") else "") + (f" : {c['note']}" if c.get("note") else "")
            if c.get("url"):
                line += f" ([lien]({c['url']}))"
            st.markdown(line)


def bullet_list(title: str, items: list[str] | None) -> None:
    if items:
        st.markdown(f"**{title}**")
        st.markdown("\n".join(f"- {item}" for item in items))


def unresolved(result: dict) -> bool:
    status = result.get("status") or result.get("decision")
    if status == "did_you_mean":
        st.warning("Nom non reconnu avec certitude. Vouliez-vous dire : " + ", ".join(result.get("suggestions", [])) + " ?")
        return True
    if status == "not_found":
        st.error("Aucun médicament correspondant dans la liste CNAM.")
        return True
    return False


def profile_from_sidebar() -> dict | None:
    st.sidebar.header("Patient")
    pregnant = st.sidebar.checkbox("Enceinte")
    breastfeeding = st.sidebar.checkbox("Allaitement")
    age = st.sidebar.number_input("Âge (années, 0 = non précisé)", min_value=0, max_value=120, value=0)
    allergies = [a.strip() for a in st.sidebar.text_input("Allergies (séparées par des virgules)").split(",") if a.strip()]
    profile = {"pregnant": pregnant, "breastfeeding": breastfeeding, "allergies": allergies}
    if age:
        profile["age_years"] = int(age)
    return profile if pregnant or breastfeeding or allergies or age else None


def show_substitute(query: str, profile: dict | None) -> None:
    verdict = service.find_substitute(query, profile)
    if unresolved(verdict):
        return
    st.subheader(verdict.get("medicine") or query)
    tier_badge(verdict.get("tier"), verdict.get("requires_validation"))
    if verdict.get("substitute"):
        st.markdown(
            f"<div class='substitute-card'>Substitut proposé : <b>{verdict['substitute']}</b></div>",
            unsafe_allow_html=True,
        )
    st.write(verdict.get("explanation", ""))
    if verdict.get("requires_validation"):
        st.info(f"Validation requise : {VALIDATION.get(verdict['requires_validation'], verdict['requires_validation'])}")
    bullet_list("Conditions", verdict.get("conditions"))
    bullet_list("Points d'attention", verdict.get("safety_notes"))
    bullet_list("Exclus pour ce patient", verdict.get("excluded_for_patient"))
    if verdict.get("alternatives"):
        st.markdown("**Autres possibilités**")
        st.table([{"Médicament": a["brand_name"], "Niveau": TIERS.get(a["tier"], (a["tier"],))[0],
                   "Validation": VALIDATION.get(a.get("requires_validation"), "aucune"),
                   "En rupture": {True: "oui", False: "non"}.get(a.get("out_of_stock"), "inconnu")}
                  for a in verdict["alternatives"]])
    citations(verdict.get("citations"))
    st.caption(verdict.get("disclaimer", ""))


def show_cheaper(query: str, max_price: float | None) -> None:
    result = service.cheaper_alternatives(query, max_price)
    if unresolved(result):
        return
    st.subheader(f"{result['medicine']} ({result.get('public_price_dt')} DT)")
    if result.get("cnam_reference_tariff_dt") is not None:
        st.write(f"Tarif de référence CNAM : {result['cnam_reference_tariff_dt']} DT, "
                 f"écart : {result['above_reference_dt']} DT")
    if not result["alternatives"]:
        st.info("Aucun équivalent strict moins cher et non signalé en rupture.")
    else:
        st.table([{"Médicament": a["brand_name"], "Prix (DT)": a["public_price_dt"], "Économie": a["saving"],
                   "Écart au tarif CNAM (DT)": a["above_reference_dt"], "Disponibilité": a["availability"]}
                  for a in result["alternatives"]])
    st.caption(result["note"])
    st.caption(result["reference_note"])
    citations(result.get("citations"))


def show_parapharmacy(result: dict) -> None:
    products = result.get("parapharmacy")
    if not products:
        return
    st.markdown("#### Parapharmacie et compléments (hors CNAM)")
    st.warning(result["parapharmacy_note"])
    for p in products:
        with st.container(border=True):
            st.markdown(f"**[{p['name']}]({p['url']})**")
            st.write(p["matched_text"])
            if p.get("usage"):
                st.caption(f"Utilisation (vendeur) : {p['usage'][:300]}")
            if p.get("precautions"):
                st.caption(f"Précautions (vendeur) : {p['precautions'][:300]}")
            st.caption(f"{p.get('price_dt')} DT · {p['availability']}")


def show_symptom(question: str) -> None:
    result = service.medicines_for_symptom(question)
    st.caption(f"Compris comme : {result.get('understood_as')}")
    if result["status"] == "not_covered":
        st.warning(result["message"])
    else:
        st.markdown("#### Médicaments remboursés (CNAM)")
        for m in result["medicines"]:
            with st.container(border=True):
                st.markdown(f"**{m['brand_name']}** ({m['active_ingredient']})")
                if m.get("needs_doctor"):
                    st.warning("Anti-infectieux : uniquement sur ordonnance, après avis du médecin.")
                st.write(m["matched_indication"])
                st.caption(f"{m.get('public_price_dt')} DT · {m['availability']}")
        st.caption(result["disclaimer"])
        citations(result.get("citations"))
    show_parapharmacy(result)


def show_leaflet(query: str, question: str, section_label: str) -> None:
    if question.strip():
        result = service.ask_leaflet(query, question)
    else:
        result = service.leaflet_section(query, SECTIONS[section_label])
    if unresolved(result):
        return
    if result["status"] == "no_leaflet":
        st.warning(result["message"])
        return
    st.subheader(result["medicine"])
    if result.get("note"):
        st.warning(result["note"])
    if "passages" in result:
        for p in result["passages"]:
            with st.container(border=True):
                st.markdown(f"**{p['section'] or 'Notice'}**")
                st.write(p["text"])
    else:
        st.markdown(f"**{result['section']}**")
        st.write(result["text"])
    st.caption(result["scope"])
    citations(result.get("citations"))


st.title("Badil")
st.caption("Trouver un substitut sûr à un médicament en rupture ou trop cher, en Tunisie.")
ready()
profile = profile_from_sidebar()
substitute_tab, cheaper_tab, symptom_tab, leaflet_tab = st.tabs(["Substitut", "Moins cher", "Symptôme", "Notice"])

with substitute_tab, st.form("substitute"):
    query = st.text_input("Médicament (français ou arabe)", placeholder="ex. Aprovel 150, أملور")
    if st.form_submit_button("Chercher un substitut") and query.strip():
        with st.spinner("Analyse en cours..."):
            show_substitute(query, profile)

with cheaper_tab, st.form("cheaper"):
    query = st.text_input("Médicament", key="cheaper_query")
    max_price = st.number_input("Prix maximum (DT, 0 = sans limite)", min_value=0.0, value=0.0, step=1.0)
    if st.form_submit_button("Comparer les prix") and query.strip():
        show_cheaper(query, max_price or None)

with symptom_tab, st.form("symptom"):
    question = st.text_input("Symptôme ou besoin", placeholder="ex. tension élevée, ضغط الدم")
    if st.form_submit_button("Chercher") and question.strip():
        with st.spinner("Recherche..."):
            show_symptom(question)

with leaflet_tab, st.form("leaflet"):
    query = st.text_input("Médicament", key="leaflet_query")
    section_label = st.selectbox("Section", list(SECTIONS))
    question = st.text_input("Ou posez une question (facultatif)", placeholder="ex. peut-on boire de l'alcool ?")
    if st.form_submit_button("Lire la notice") and query.strip():
        show_leaflet(query, question, section_label)
