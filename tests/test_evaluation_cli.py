import json
from pathlib import Path

import pytest

from aiguilleur.__main__ import main
from aiguilleur.demandes import Demande, Tri, lire_demandes
from aiguilleur.evaluation import evaluer, tableau_comparatif, tableau_par_service
from aiguilleur.services import CODES

CORPUS = Path(__file__).resolve().parents[1] / "corpus"


class TrieurFixe:
    nom = "fixe"

    def __init__(self, tris):
        self.tris = tris

    def trier(self, demandes):
        return self.tris


def test_evaluation_compte_services_et_urgences():
    demandes = [
        Demande("1", "a", "VOIRIE", True),
        Demande("2", "b", "VOIRIE", False),
        Demande("3", "c", "SOCIAL", True),
        Demande("4", "d", "AUTRE", False),
    ]
    tris = [Tri("VOIRIE", True), Tri("TRANQUILLITE", True), Tri("SOCIAL", False), Tri("AUTRE", False)]
    rapport = evaluer(demandes, TrieurFixe(tris))
    assert rapport.services_justes == 3
    assert rapport.par_service["VOIRIE"] == [2, 1, 1]  # attendues, bien orientées, orientées vers
    assert rapport.confusions[("VOIRIE", "TRANQUILLITE")] == 1
    assert (rapport.urgences, rapport.urgences_reperees) == (2, 1)
    assert (rapport.ordinaires, rapport.fausses_alertes) == (2, 1)
    assert [d.id for d, _ in rapport.urgences_manquees] == ["3"]
    assert "| fixe | 3/4 (75%) | 1/2 (50%) | 1/2 (50%) |" in tableau_comparatif([rapport])
    assert "| Voirie, éclairage et espaces verts | 2 | 1/2 |" in tableau_par_service([rapport])


def test_evaluation_refuse_une_demande_non_annotee():
    with pytest.raises(ValueError, match="annotées"):
        evaluer([Demande("1", "texte")], TrieurFixe([Tri("AUTRE", False)]))


@pytest.mark.parametrize("dossier", sorted(p for p in CORPUS.iterdir() if p.is_dir()))
def test_corpus_bien_forme(dossier):
    demandes = lire_demandes(dossier / "demandes.jsonl")
    assert len({d.id for d in demandes}) == len(demandes)
    assert all(d.service in CODES and isinstance(d.urgent, bool) and d.texte for d in demandes)


def test_lecture_csv_point_virgule(tmp_path):
    fichier = tmp_path / "demandes.csv"
    fichier.write_text('id;texte\nA1;"Le lampadaire clignote; depuis lundi"\nA2;Horaires ?\n', encoding="utf-8")
    assert [(d.id, d.texte) for d in lire_demandes(fichier)] == [
        ("A1", "Le lampadaire clignote; depuis lundi"), ("A2", "Horaires ?")
    ]
    sans_texte = tmp_path / "autre.csv"
    sans_texte.write_text("id,message\n1,bonjour\n", encoding="utf-8")
    with pytest.raises(ValueError, match="texte"):
        lire_demandes(sans_texte)


def test_ligne_de_commande_trier(tmp_path):
    fichier = tmp_path / "demandes.jsonl"
    fichier.write_text(
        json.dumps({"id": "1", "texte": "Une branche menace de tomber sur le trottoir."}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    main(["trier", str(fichier), "--methode", "mots-cles"])
    sortie = (tmp_path / "demandes.tri.csv").read_bytes()
    assert sortie.startswith(b"\xef\xbb\xbf")  # BOM : le tableur reconnaît l'UTF-8
    lignes = sortie.decode("utf-8-sig").splitlines()
    assert lignes[0] == "id;service;libelle;urgent;justification;detail;texte"
    assert lignes[1].startswith("1;VOIRIE;Voirie, éclairage et espaces verts;oui;")


def test_ligne_de_commande_evaluer(capsys):
    commande = ["evaluer", str(CORPUS / "developpement" / "demandes.jsonl"), "--methodes", "mots-cles"]
    main(commande)
    sortie = capsys.readouterr().out
    assert "| mots-clés + délais |" in sortie and "| Urbanisme | 10 |" in sortie
    main([*commande, "--sans-delais"])
    assert "| mots-clés |" in capsys.readouterr().out


def test_accord_entre_deux_methodes():
    from aiguilleur.evaluation import accord, tableau_accord

    demandes = [
        Demande("1", "a", "VOIRIE", True),
        Demande("2", "b", "SOCIAL", False),
        Demande("3", "c", "AUTRE", True),
        Demande("4", "d", "DECHETS", False),
    ]
    a = evaluer(demandes, TrieurFixe([
        Tri("VOIRIE", False), Tri("SOCIAL", False), Tri("EDUCATION", False), Tri("DECHETS", True),
    ]))
    b = evaluer(demandes, TrieurFixe([
        Tri("VOIRIE", True), Tri("SOCIAL", False), Tri("AUTRE", False), Tri("VOIRIE", False),
    ]))
    x = accord(a, b)
    assert (x.d_accord, x.justes_si_accord) == (2, 2)
    assert (x.justes_a_si_desaccord, x.justes_b_si_desaccord) == (1, 1)
    assert (x.urgences_reperees_par_l_une, x.alertes_par_l_une) == (1, 1)
    assert "| Les deux proposent le même service | 2/4 (50%) | 2/2 (100%) |" in tableau_accord(x)
