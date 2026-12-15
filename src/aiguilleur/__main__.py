"""Ligne de commande.

    aiguilleur trier demandes.csv
    aiguilleur evaluer corpus/controle/demandes.jsonl --exemples corpus/developpement/demandes.jsonl
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from .delais import TrieurAvecDelais
from .demandes import Demande, Trieur, lire_demandes
from .evaluation import accord, details, evaluer, tableau_accord, tableau_comparatif, tableau_par_service
from .llm import ClientOllama, TrieurCombine, TrieurLLM, TrieurLLMExemples
from .mots_cles import TrieurMotsCles
from .services import PAR_CODE
from .voisins import EmbeddingsOllama, TrieurVoisins

METHODES = ("mots-cles", "voisins", "llm", "llm+mots-cles", "llm+exemples")


_CLIENTS: dict[tuple[str, str], ClientOllama] = {}


def _trieur(nom: str, args: argparse.Namespace) -> Trieur:
    """La méthode demandée, complétée par le calcul des délais (sauf ``--sans-delais``)."""
    trieur = _methode(nom, args)
    return trieur if args.sans_delais else TrieurAvecDelais(trieur, args.reception)


def _methode(nom: str, args: argparse.Namespace) -> Trieur:
    if nom == "mots-cles":
        return TrieurMotsCles()
    if nom == "voisins":
        if not args.exemples:
            sys.exit("La méthode « voisins » a besoin de demandes déjà triées : --exemples FICHIER")
        return TrieurVoisins(lire_demandes(args.exemples), EmbeddingsOllama(url=args.url))
    if nom not in ("llm", "llm+mots-cles", "llm+exemples"):
        sys.exit(f"Méthode inconnue : {nom} (choix : {', '.join(METHODES)})")
    cle = (args.modele, args.url)
    if cle not in _CLIENTS:  # un seul client : « llm+mots-cles » réutilise les réponses de « llm »
        client = ClientOllama(modele=args.modele, url=args.url)
        if not client.disponible():
            sys.exit(f"Ollama est injoignable sur {args.url}. Lancez « ollama serve ».")
        _CLIENTS[cle] = client
    if nom == "llm+exemples":
        if not args.exemples:
            sys.exit("La méthode « llm+exemples » a besoin de demandes déjà triées : --exemples FICHIER")
        return TrieurLLMExemples(_CLIENTS[cle], lire_demandes(args.exemples), EmbeddingsOllama(url=args.url))
    return TrieurLLM(_CLIENTS[cle]) if nom == "llm" else TrieurCombine(_CLIENTS[cle])


def _commande_trier(args: argparse.Namespace) -> None:
    source = Path(args.fichier)
    demandes = lire_demandes(source)
    # Avec un historique trié, la méthode qui a donné les meilleurs résultats ; sinon le modèle seul.
    methode = args.methode or ("llm+exemples" if args.exemples else "llm")
    tris = _trieur(methode, args).trier(demandes)
    sortie = Path(args.sortie) if args.sortie else source.with_name(f"{source.stem}.tri.csv")
    # Point-virgule et BOM : le fichier s'ouvre directement dans un tableur français.
    with sortie.open("w", encoding="utf-8-sig", newline="") as fichier:
        ecrivain = csv.writer(fichier, delimiter=";")
        ecrivain.writerow(["id", "service", "libelle", "urgent", "justification", "detail", "texte"])
        for demande, tri in zip(demandes, tris):
            ecrivain.writerow([
                demande.id, tri.service, PAR_CODE[tri.service].libelle, "oui" if tri.urgent else "non",
                tri.justification, tri.detail, demande.texte,
            ])
    urgentes = sum(t.urgent for t in tris)
    print(f"{len(tris)} demandes triées ({methode}) → {sortie} ; {urgentes} signalées urgentes.")
    print("Les urgences sont à vérifier en premier ; le tri reste une proposition à valider.")


def _commande_evaluer(args: argparse.Namespace) -> None:
    demandes: list[Demande] = lire_demandes(args.fichier)
    noms = args.methodes.split(",")
    for nom in ("voisins", "llm+exemples"):
        if nom in noms and not args.exemples:
            noms.remove(nom)
            print(f"(méthode « {nom} » ignorée : indiquez --exemples)\n")
    rapports = [evaluer(demandes, _trieur(nom, args)) for nom in noms]
    if args.exemples and Path(args.exemples).resolve() == Path(args.fichier).resolve():
        print("(voisins : chaque demande est comparée aux autres, jamais à elle-même)\n")
    print(tableau_comparatif(rapports))
    print()
    print(tableau_par_service(rapports))
    par_nom = dict(zip(noms, rapports))
    if "voisins" in par_nom and "llm" in par_nom:
        print()
        print(tableau_accord(accord(par_nom["voisins"], par_nom["llm"])))
    if args.details:
        for rapport in rapports:
            print()
            print(details(rapport))


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        prog="aiguilleur",
        description="Tri des demandes adressées à une mairie, 100 % local : service destinataire et urgence.",
    )
    commun = argparse.ArgumentParser(add_help=False)
    commun.add_argument("--modele", default="mistral", help="modèle Ollama (défaut : mistral)")
    commun.add_argument("--url", default="http://127.0.0.1:11434", help="adresse du serveur Ollama")
    commun.add_argument("--exemples", help="demandes déjà triées (JSONL ou CSV) pour la méthode « voisins »")
    commun.add_argument("--sans-delais", action="store_true",
                        help="ne pas signaler urgentes les demandes dont le délai expire dans les deux jours")
    commun.add_argument("--reception", type=date.fromisoformat, metavar="AAAA-MM-JJ",
                        help="jour de réception des demandes qui n'ont pas de colonne « reception »")
    sous = parser.add_subparsers(dest="commande", required=True)

    p = sous.add_parser("trier", parents=[commun], help="trier un fichier de demandes")
    p.add_argument("fichier", help="CSV (colonne « texte ») ou JSONL")
    p.add_argument("--methode", choices=METHODES,
                   help="défaut : llm+exemples si --exemples est donné, sinon llm")
    p.add_argument("-o", "--sortie", help="fichier CSV de sortie")
    p.set_defaults(fonction=_commande_trier)

    p = sous.add_parser("evaluer", parents=[commun], help="comparer les méthodes sur des demandes annotées")
    p.add_argument("fichier", help="demandes annotées (JSONL)")
    p.add_argument("--methodes", default=",".join(METHODES), help=f"parmi {', '.join(METHODES)}")
    p.add_argument("--details", action="store_true")
    p.set_defaults(fonction=_commande_evaluer)

    args = parser.parse_args(argv)
    args.fonction(args)


if __name__ == "__main__":
    main()
