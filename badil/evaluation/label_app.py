import csv
import os

import streamlit as st

from badil.evaluation.labeling import SHEET_FILE

FIELDS = ["pair_id", "active_ingredient", "medicine_a", "medicine_b", "label", "labeled_by", "comment"]
CHOICES = [("equivalent", "Équivalent"), ("not_equivalent", "Pas équivalent"), ("unsure", "Je ne sais pas")]
GUIDE = (
    "**Équivalent** : même principe actif, même dosage et même forme, substituable directement "
    "(la taille de la boîte peut différer). **Pas équivalent** : dosage, forme ou libération différents. "
    "**Je ne sais pas** : impossible à dire avec le nom seul."
)


def load_rows() -> list[dict]:
    with SHEET_FILE.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def save_rows(rows: list[dict]) -> None:
    partial = SHEET_FILE.with_suffix(".partial")
    with partial.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(partial, SHEET_FILE)


def first_unlabeled(rows: list[dict]) -> int:
    return next((i for i, row in enumerate(rows) if not row["label"].strip()), len(rows))


st.set_page_config(page_title="Badil : étiquetage", layout="centered")
st.title("Étiquetage des paires")
st.caption(GUIDE)

rows = load_rows()
done = sum(1 for row in rows if row["label"].strip())
st.progress(done / len(rows), text=f"{done} / {len(rows)} paires étiquetées")
labeler = st.text_input("Votre nom", key="labeler")

if "position" not in st.session_state:
    st.session_state.position = first_unlabeled(rows)
position = st.session_state.position

if position >= len(rows):
    st.success("Toutes les paires sont étiquetées. Calculez le résultat avec : python -m badil.evaluation.labeling score")
    if st.button("Revoir la dernière paire"):
        st.session_state.position = len(rows) - 1
        st.rerun()
    st.stop()

row = rows[position]
st.subheader(f"{row['pair_id']} : {row['active_ingredient']}")
left, right = st.columns(2)
left.markdown(f"**A**\n\n{row['medicine_a']}")
right.markdown(f"**B**\n\n{row['medicine_b']}")
if row["label"]:
    st.info(f"Étiquette actuelle : {dict(CHOICES).get(row['label'], row['label'])}")
comment = st.text_input("Commentaire (facultatif)", value=row["comment"], key=f"comment_{position}")

buttons = st.columns(len(CHOICES))
for column, (value, label) in zip(buttons, CHOICES):
    if column.button(label, use_container_width=True, disabled=not labeler.strip()):
        row.update(label=value, labeled_by=labeler.strip(), comment=comment.strip())
        save_rows(rows)
        st.session_state.position = first_unlabeled(rows) if position + 1 >= len(rows) else position + 1
        st.rerun()
if not labeler.strip():
    st.caption("Indiquez votre nom pour activer les boutons.")

back, skip = st.columns(2)
if back.button("Paire précédente", disabled=position == 0):
    st.session_state.position = position - 1
    st.rerun()
if skip.button("Passer pour l'instant"):
    st.session_state.position = position + 1
    st.rerun()
