"""Tri des demandes adressées à une mairie, 100 % local.

Exemple ::

    from aiguilleur import ClientOllama, Demande, TrieurLLM

    tri = TrieurLLM(ClientOllama()).trier([Demande("1", "Un arbre menace de tomber rue Haute.")])[0]
    print(tri.service, tri.urgent, tri.justification)
"""

from .demandes import Demande, Tri, lire_demandes
from .llm import ClientOllama, TrieurCombine, TrieurLLM
from .mots_cles import TrieurMotsCles
from .services import CODES, SERVICES
from .voisins import EmbeddingsOllama, TrieurVoisins

__all__ = [
    "CODES",
    "SERVICES",
    "ClientOllama",
    "Demande",
    "EmbeddingsOllama",
    "Tri",
    "TrieurCombine",
    "TrieurLLM",
    "TrieurMotsCles",
    "TrieurVoisins",
    "lire_demandes",
]
__version__ = "0.1.0"
