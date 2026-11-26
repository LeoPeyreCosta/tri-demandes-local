import pytest

from aiguilleur.demandes import Demande, normaliser, trouve
from aiguilleur.llm import TrieurCombine, TrieurLLM, analyser_reponse, justification_presente
from aiguilleur.mots_cles import TrieurMotsCles
from aiguilleur.voisins import TrieurVoisins


# -------------------------------------------------------------- mots-clés
def test_normalisation_et_mots_exacts_ou_prefixes():
    texte = normaliser("Un TROU sur la chaussée ! J'ai trouvé deux poubelles.")
    assert texte == "un trou sur la chaussee j ai trouve deux poubelles"
    assert trouve(texte, "trou") and not trouve("j ai trouve", "trou")  # « trou » : mot exact
    assert trouve(texte, "poubelle*")  # « poubelle* » : début de mot
    assert trouve(texte, "chaussee*") and not trouve(texte, "haussee*")


def test_mots_cles_service_urgence_et_defaut():
    trieur = TrieurMotsCles()
    tri = trieur.trier_une("Une branche d'arbre menace de tomber sur le trottoir.")
    assert (tri.service, tri.urgent) == ("VOIRIE", True)
    assert "arbre" in tri.detail and "urgence" in tri.detail
    assert trieur.trier_une("Bonjour, une question générale.").service == "AUTRE"
    # Méthode naïve : le mot « urgent » suffit à déclencher l'alerte.
    assert trieur.trier_une("URGENT : horaires de la médiathèque ?").urgent


# ------------------------------------------------------ plus proches voisins
EXEMPLES = [
    Demande("e1", "trou dans la chaussee avenue", "VOIRIE", True),
    Demande("e2", "lampadaire eteint dans la rue", "VOIRIE", False),
    Demande("e3", "inscription cantine ecole", "EDUCATION", False),
    Demande("e4", "tarif cantine ecole primaire", "EDUCATION", False),
]


def test_voisins_vote_et_exclusion_de_soi(embeddings_factices):
    trieur = TrieurVoisins(EXEMPLES, embeddings_factices, k=2)
    tris = trieur.trier([Demande("n1", "cantine de l ecole"), Demande("e1", "trou dans la chaussee avenue")])
    assert tris[0].service == "EDUCATION" and not tris[0].urgent
    # e1 ne se compare pas à lui-même : il reste e2 (voirie) parmi ses voisins.
    assert "e1 (" not in tris[1].detail and tris[1].service == "VOIRIE"


def test_voisins_urgence_par_seuil(embeddings_factices):
    trieur = TrieurVoisins(EXEMPLES, embeddings_factices, k=2, seuil_urgence=0.4)
    assert trieur.trier([Demande("n", "trou dans la chaussee et lampadaire eteint")])[0].urgent


def test_voisins_sans_exemple_annote(embeddings_factices):
    with pytest.raises(ValueError, match="aucun exemple"):
        TrieurVoisins([Demande("x", "texte")], embeddings_factices).trier([Demande("n", "texte")])


# ------------------------------------------------------- modèle de langue
def test_reponse_du_modele():
    assert analyser_reponse('{"service": "VOIRIE", "urgent": true, "extrait": " un trou "}') == {
        "service": "VOIRIE", "urgent": True, "justification": "un trou"
    }
    assert analyser_reponse('{"service": "POMPIERS", "urgent": "oui"}')["service"] == "AUTRE"
    assert analyser_reponse('{"service": "POMPIERS", "urgent": "oui"}')["urgent"] is False
    illisible = analyser_reponse('{"service": "VOIRIE", "extrait": "un trou dans la chau')
    assert illisible["illisible"] and illisible["urgent"] and illisible["service"] == "AUTRE"


def test_justification_retrouvee_a_quelques_mots_pres():
    message = "Il manque la plaque d'égout au coin de la rue Basse, il y a un trou béant."
    assert justification_presente("il manque la plaque d'égout au coin de la rue Basse", message)
    assert justification_presente("il manque la plaque d'égout au coin de rue Basse", message)
    assert not justification_presente("La demande concerne un danger sur la voirie.", message)


def test_trieur_llm_retire_une_justification_inventee(client_factice):
    message = "Le lampadaire devant chez moi clignote."
    client = client_factice({message: {
        "service": "VOIRIE", "urgent": False, "justification": "La demande concerne l'éclairage public.",
    }})
    tri = TrieurLLM(client).trier([Demande("1", message)])[0]
    assert tri.service == "VOIRIE" and tri.justification == ""
    assert tri.detail.startswith("justification absente du message")


def test_trieur_combine_ajoute_l_urgence_des_mots_cles(client_factice):
    demandes = [Demande("1", "Une fuite de gaz dans l'escalier."), Demande("2", "Horaires de la mairie ?")]
    client = client_factice()  # le modèle ne signale rien
    tris = TrieurCombine(client).trier(demandes)
    assert [t.urgent for t in tris] == [True, False]
    assert "urgence ajoutée par les mots-clés" in tris[0].detail


def test_modele_avec_exemples(client_factice, embeddings_factices):
    from aiguilleur.llm import TrieurLLMExemples

    message = "Un trou dans la chaussée de l'avenue."
    client = client_factice({message: {
        "service": "VOIRIE", "urgent": True, "justification": "lampadaire eteint dans la rue",
    }})
    trieur = TrieurLLMExemples(client, EXEMPLES, embeddings_factices, k=2)
    tri = trieur.trier([Demande("n1", message)])[0]
    assert (tri.service, tri.urgent) == ("VOIRIE", True)
    assert "e1" in tri.detail
    # Les deux exemples les plus proches sont montrés au modèle, avec leur service.
    assert "→ VOIRIE (urgent)" in client.exemples[0] and "→ EDUCATION" not in client.exemples[0]
    # L'extrait vient d'un exemple, pas du message : il est retiré.
    assert tri.justification == "" and tri.detail.startswith("justification absente")
