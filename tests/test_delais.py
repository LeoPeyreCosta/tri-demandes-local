from datetime import date

import pytest

from aiguilleur.delais import (
    DELAIS_LEGAUX, TrieurAvecDelais, delai_proche, echeance_legale, est_ouvrable, jour_du_message,
)
from aiguilleur.demandes import Demande, lire_demandes
from aiguilleur.mots_cles import TrieurMotsCles

MARDI = date(2026, 12, 15)
REGLES = {r.nom: r for r in DELAIS_LEGAUX}


def restant(texte: str, reception: date | None = None) -> int | None:
    delai = delai_proche(texte, reception, aujourd_hui=MARDI)
    return delai.restant if delai else None


# ---------------------------------------------------------- jour du message
@pytest.mark.parametrize("texte, attendu", [
    ("Nous sommes le mardi 15 décembre 2026 et j'attends.", (MARDI, True)),
    ("Je vous écris ce mardi 15 décembre au sujet du permis.", (MARDI, True)),
    ("Je suis passé hier, lundi 14 décembre, au cimetière.", (MARDI, True)),
    ("Il faut répondre demain, mercredi 16 décembre.", (MARDI, True)),
    ("On est mardi et je n'ai rien reçu.", (MARDI, False)),
    ("Les inscriptions ferment demain mercredi à midi.", (MARDI, False)),
    ("Bonjour, je voudrais un acte de naissance.", (None, False)),
])
def test_jour_du_message(texte, attendu):
    assert jour_du_message(texte, MARDI) == attendu


def test_quantieme_sans_le_mois():
    """« Nous sommes mardi 15 » : le mardi 15 le plus proche, daté au jour près."""
    assert jour_du_message("Nous sommes mardi 15, que faire ?", date(2027, 1, 4)) == (MARDI, True)
    assert jour_du_message("Nous sommes mardi 15 h, que faire ?", MARDI) == (MARDI, False)
    texte = ("J'ai reçu vendredi 11 décembre une lettre qui refuse mon inscription sur la liste électorale. "
             "Nous sommes mardi 15 : quel est le délai pour contester ?")
    delai = delai_proche(texte, aujourd_hui=date(2027, 1, 4))
    assert delai and delai.echeance == date(2026, 12, 16) and delai.restant == 1


def test_annee_devinee_par_le_jour_de_la_semaine():
    # Le 10 décembre est un jeudi en 2026 ; le 15 janvier le plus proche est celui de 2027.
    assert jour_du_message("Je vous écris ce jeudi 10 décembre.", date(2027, 3, 1)) == (date(2026, 12, 10), True)
    assert restant("Le dossier doit être déposé avant le 15 janvier.", date(2027, 1, 14)) == 1


# --------------------------------------------------------- échéances écrites
@pytest.mark.parametrize("texte, attendu", [
    ("Les inscriptions à la cantine ferment demain à midi et le site plante.", 1),
    ("Je dois rendre le dossier avant après-demain.", 2),
    ("La date limite de dépôt, c'est ce soir minuit !", 0),
    ("On me demande l'attestation sous 48 heures.", 2),
    ("Notre vol part après-demain et mon passeport est périmé.", 2),
    ("Nous sommes mardi ; le dossier de subvention doit partir au plus tard jeudi.", 2),
    ("On est mardi, la candidature est à envoyer avant le 17.", None),  # quantième inutilisable sans date complète
    ("Nous sommes le mardi 15 décembre, la candidature est à envoyer avant le 17.", 2),
    # Pas des échéances de deux jours :
    ("Les inscriptions ferment le 30 janvier, nous sommes le 15 décembre.", None),
    ("À quelle heure ferme la mairie demain ?", None),
    ("La piscine est-elle ouverte demain ?", None),
    ("URGENT : je voudrais réserver une salle pour le 20 mars 2027.", None),
    ("Le camion des poubelles n'est pas passé hier.", None),
    ("Le dossier est à rendre avant vendredi.", None),  # quel jour sommes-nous ?
])
def test_echeances_ecrites(texte, attendu):
    assert restant(texte) == attendu


def test_date_de_reception_donnee():
    assert restant("Le dossier est à rendre avant jeudi.", MARDI) == 2
    assert restant("Le dossier est à rendre avant vendredi.", MARDI) is None  # trois jours
    assert restant("Le formulaire est à renvoyer avant le 16/12/2026.", MARDI) == 1


# ------------------------------------------------------------- délais légaux
@pytest.mark.parametrize("texte, attendu", [
    ("Notre fils est né jeudi. Nous sommes mardi, comment le déclarer ?", 0),
    ("Notre fils est né hier. Comment le déclarer ?", None),
    ("Ma voisine ne sort plus, je ne l'ai pas vue depuis trois jours.", None),  # « ne » n'est pas « né »
    ("Ma fille est née il y a 4 jours, la naissance a déjà été déclarée. Et la crèche ?", None),
    ("Nous sommes le 15 décembre. Le panneau du permis de construire est affiché depuis le 16 octobre.", 1),
    ("Nous sommes le 15 décembre. La concession est arrivée à échéance le 17 décembre 2024.", 2),
    ("Nous sommes le 15 décembre. La concession est arrivée à échéance le 17 décembre 2025.", None),
    ("Nous avons emménagé il y a une semaine, quels papiers pour l'école de ma fille ?", 1),
])
def test_delais_legaux(texte, attendu):
    assert restant(texte) == attendu


def test_calcul_des_echeances():
    naissance = REGLES["déclaration de naissance"]
    # Née le mardi 22 décembre : le 5e jour est un dimanche, reporté au lundi 28.
    assert echeance_legale(date(2026, 12, 22), naissance) == date(2026, 12, 28)
    recensement = REGLES["recensement citoyen"]
    assert echeance_legale(date(2026, 9, 20), recensement) == date(2026, 12, 31)
    # 31 décembre + 2 mois : le 28 février.
    assert echeance_legale(date(2026, 12, 31), REGLES["recours contre une décision"]) == date(2027, 2, 28)
    # Huit jours ouvrés après le 22 décembre : ni Noël, ni le 1er janvier, ni les fins de semaine.
    assert echeance_legale(date(2026, 12, 22), REGLES["reprise d'un animal en fourrière"]) == date(2027, 1, 5)


def test_jours_feries():
    assert not est_ouvrable(date(2027, 3, 29))  # lundi de Pâques
    assert not est_ouvrable(date(2027, 5, 6))  # Ascension
    assert not est_ouvrable(date(2026, 12, 25))
    assert est_ouvrable(date(2026, 12, 24))


# ---------------------------------------------------------------------- tri
def test_trieur_avec_delais(tmp_path):
    fichier = tmp_path / "demandes.csv"
    fichier.write_text("id;texte;reception\n1;Notre fille est née jeudi. Comment la déclarer ?;2026-12-15\n"
                       "2;Quels sont les horaires de la déchèterie ?;\n", encoding="utf-8")
    demandes = lire_demandes(fichier)
    assert [d.reception for d in demandes] == [MARDI, None]
    trieur = TrieurAvecDelais(TrieurMotsCles())
    tris = trieur.trier(demandes)
    assert trieur.nom == "mots-clés + délais"
    assert [t.urgent for t in tris] == [True, False]
    assert "déclaration de naissance : mardi 15 décembre 2026, aujourd'hui" in tris[0].detail


def test_urgence_de_la_methode_conservee():
    tri = TrieurAvecDelais(TrieurMotsCles()).trier([Demande("1", "Une branche menace de tomber.")])[0]
    assert tri.urgent
