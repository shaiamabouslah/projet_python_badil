from badil.linking.medtn_check import link_problems


def page(url, name, dosage="", form=""):
    return {"source_url": f"https://www.med.tn/medicament/{url}", "commercial_name": name, "dosage": dosage, "form": form}


def test_wrong_variant_brand_and_form_are_caught():
    assert link_problems("PANADOL EXTRA  Comp  Bt 8", "PARACETAMOL+CAFEINE",
                         page("panadol-rhume-et-grippe---comp.-pell.-b-16-15280.html", "PANADOL RHUME ET GRIPPE")) == ["variante rhume", "variante absente extra"]
    assert "autre marque" in link_problems("ATOR Comp Pell 20 MG BT 90", "ATORVASTATINE",
                                           page("tahor-20-mg-comp.-pell.-b-28-16579.html", "TAHOR", "20 mg"))
    assert "autre forme" in link_problems("ZANTAC Comp 150mg Bt 20", "RANITIDINE",
                                          page("zantac-50-mg-sol.inj.-b-5-2-ml-35872.html", "ZANTAC", "50 mg", "Solution injectable"))


def test_correct_pages_pass():
    assert link_problems("PANADOL EXTRA  Comp  Bt 8", "PARACETAMOL+CAFEINE",
                         page("panadol-extra-comp.pell.sec.-bt-8-3159.html", "PANADOL EXTRA", "", "Comprimé pelliculé")) == []
    assert link_problems("AUGMENTIN 1gr/125mg Pdre Susp Or bt 12", "AMOXICILLINE+ACIDE CLAVULANIQUE",
                         page("augmentin-adulte-1-gr-125-mg-pdre.-susp.html", "AUGMENTIN ADULTE", "1 gr")) == []


def test_missing_variant_and_unitless_dose_are_caught():
    assert link_problems("PANADOL EXTRA Comp  pell. Bt 16", "PARACETAMOL+CAFEINE",
                         page("panadol-500-mg-comp.-pell.-sec.-b-480-16192.html", "PANADOL", "500 mg")) == ["variante absente extra"]
    assert link_problems("PANADOL 500 Comp  Bt 8", "PARACETAMOL",
                         page("panadol-1gr-comp.pell.sec.-bt-8-1353.html", "PANADOL", "1 gr")) == ["autre dosage"]
    assert link_problems("MOSCONTIN Comp enr LP 30mg Bt 14", "MORPHINE",
                         page("moscontin-30-30-mg-comp.-a-liberation-prolongee-b-14-16650.html", "MOSCONTIN", "30 MG")) == []
    assert link_problems("RINOSAL Spray Nasal 50 µgr  Fl 120 Doses", "BECLOMETASONE",
                         page("rinosal-50-microg-spray-nasal-fl-120-doses-3066.html", "RINOSAL", "50 µg")) == []


def test_combination_doses_and_routes():
    assert link_problems("COAPROVEL Comp Pell 300 MG/25 MG BT 30", "IRBESARTAN+HYDROCHLOROTHIAZIDE",
                         page("coaprovel-300-mg-12.5-mg-comp.-pell.-b-28-15662.html", "COAPROVEL", "300 mg/12.5 mg")) == ["autre dosage"]
    assert link_problems("AUGMENTIN 1gr/125mg Pdre Susp Or bt 12", "AMOXICILLINE+ACIDE CLAVULANIQUE",
                         page("augmentin-adulte-1-gr-125-mg-pdre.-susp.html", "AUGMENTIN ADULTE", "1 gr/125 mg")) == []
    assert link_problems("DEXONE 8 Sol Inj 8 mg Bt 1/2ml", "DEXAMETHASONE",
                         page("dexone-8-sol-inj.html", "DEXONE", "8 mg/2ml", "Solution injectable")) == []
    assert link_problems("PENTASA  Glé Sach 1gr  Bt 2*60", "MESALAZINE",
                         page("pentasa-1-gr-suppositoire-b-30-15549.html", "PENTASA", "1 gr", "Suppositoire")) == ["autre forme"]
    assert link_problems("CO-LOSAR FORT Comp Pell Sec 100 MG/25MG BT 30", "LOSARTAN+HYDROCHLOROTHIAZIDE",
                         page("co-medzar-fort-100-mg-25-mg.html", "CO-MEDZAR FORT", "100 mg/25 mg"))[0] == "autre marque"
