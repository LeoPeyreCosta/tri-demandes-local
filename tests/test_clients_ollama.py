"""Le contrat avec Ollama : ce qui est envoyé et ce qui est relu (sans réseau)."""

from aiguilleur import llm, voisins
from aiguilleur.llm import ClientOllama
from aiguilleur.voisins import EmbeddingsOllama


class Reponse:
    def __init__(self, donnees):
        self.donnees = donnees

    def raise_for_status(self):
        pass

    def json(self):
        return self.donnees


def test_modele_requete_plafonnee_et_cache(monkeypatch):
    envois = []

    def post(url, json, timeout):
        envois.append(json)
        return Reponse({"message": {"content": '{"service": "VOIRIE", "urgent": true, "extrait": "un trou"}'}})

    monkeypatch.setattr(llm.requests, "post", post)
    client = ClientOllama()
    assert client.classer("Il y a un trou.") == {"service": "VOIRIE", "urgent": True, "justification": "un trou"}
    client.classer("Il y a un trou.")
    assert len(envois) == 1  # la seconde réponse vient du cache
    assert envois[0]["options"] == {"temperature": 0, "num_predict": 300}
    assert envois[0]["format"]["properties"]["service"]["enum"][-1] == "AUTRE"


def test_embeddings_requete(monkeypatch):
    envois = []

    def post(url, json, timeout):
        envois.append((url, json))
        return Reponse({"embeddings": [[1.0, 0.0], [0.0, 1.0]]})

    monkeypatch.setattr(voisins.requests, "post", post)
    vecteurs = EmbeddingsOllama().vecteurs(["un", "deux"])
    assert vecteurs == [[1.0, 0.0], [0.0, 1.0]]
    url, corps = envois[0]
    assert url.endswith("/api/embed") and corps == {"model": "bge-m3", "input": ["un", "deux"]}


def test_exemples_places_avant_le_message(monkeypatch):
    envois = []

    def post(url, json, timeout):
        envois.append(json)
        return Reponse({"message": {"content": '{"service": "VOIRIE", "urgent": false, "extrait": ""}'}})

    monkeypatch.setattr(llm.requests, "post", post)
    client = ClientOllama()
    client.classer("Lampadaire éteint.", "- « Un réverbère clignote » → VOIRIE")
    client.classer("Lampadaire éteint.")  # sans exemples : autre requête, pas le cache
    avec, sans = (e["messages"][1]["content"] for e in envois)
    assert avec.startswith("Demandes déjà triées") and avec.endswith("Message à orienter :\nLampadaire éteint.")
    assert sans == "Lampadaire éteint."
