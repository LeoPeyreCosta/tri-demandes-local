"""Mesure et comparaison des méthodes sur des demandes annotées.

Indicateurs :

* **service juste** : part des demandes envoyées au bon service ; détail
  par service (rappel : demandes du service bien orientées ; précision :
  demandes orientées vers ce service qui lui revenaient) ;
* **urgences repérées** : part des demandes urgentes signalées comme telles.
  C'est l'indicateur qui compte le plus : une urgence manquée attend son tour
  dans la file ordinaire ;
* **fausses alertes** : demandes ordinaires signalées urgentes. Elles coûtent
  du temps aux agents, pas de risque pour les usagers.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field

from .demandes import Demande, Tri, Trieur
from .services import CODES, PAR_CODE


@dataclass
class RapportMethode:
    nom: str
    total: int = 0
    services_justes: int = 0
    #: Par service : (demandes attendues, bien orientées, orientées vers lui).
    par_service: dict[str, list[int]] = field(default_factory=lambda: {c: [0, 0, 0] for c in CODES})
    confusions: Counter[tuple[str, str]] = field(default_factory=Counter)
    urgences: int = 0
    urgences_reperees: int = 0
    ordinaires: int = 0
    fausses_alertes: int = 0
    urgences_manquees: list[tuple[Demande, Tri]] = field(default_factory=list)
    alertes_en_trop: list[tuple[Demande, Tri]] = field(default_factory=list)
    erreurs_service: list[tuple[Demande, Tri]] = field(default_factory=list)
    justifications_retirees: int = 0
    duree_s: float = 0.0
    #: Les demandes et leurs tris, dans l'ordre : pour comparer deux méthodes.
    demandes: list[Demande] = field(default_factory=list)
    tris: list[Tri] = field(default_factory=list)


def evaluer(demandes: list[Demande], trieur: Trieur) -> RapportMethode:
    annotees = [d for d in demandes if d.service and d.urgent is not None]
    if len(annotees) != len(demandes):
        raise ValueError("toutes les demandes doivent être annotées (service et urgence)")
    depart = time.perf_counter()
    tris = trieur.trier(annotees)
    rapport = RapportMethode(trieur.nom, total=len(annotees), duree_s=time.perf_counter() - depart)
    rapport.demandes, rapport.tris = annotees, list(tris)
    for demande, tri in zip(annotees, tris):
        attendu = demande.service or ""  # toujours renseigné : vérifié plus haut
        rapport.par_service[attendu][0] += 1
        rapport.par_service[tri.service][2] += 1
        if tri.service == attendu:
            rapport.services_justes += 1
            rapport.par_service[attendu][1] += 1
        else:
            rapport.confusions[(attendu, tri.service)] += 1
            rapport.erreurs_service.append((demande, tri))
        if demande.urgent:
            rapport.urgences += 1
            if tri.urgent:
                rapport.urgences_reperees += 1
            else:
                rapport.urgences_manquees.append((demande, tri))
        else:
            rapport.ordinaires += 1
            if tri.urgent:
                rapport.fausses_alertes += 1
                rapport.alertes_en_trop.append((demande, tri))
        if tri.detail.startswith("justification absente"):
            rapport.justifications_retirees += 1
    return rapport


def _part(n: int, total: int) -> str:
    return f"{n}/{total} ({n / total:.0%})".replace(".", ",") if total else "–"


def tableau_comparatif(rapports: list[RapportMethode]) -> str:
    lignes = [
        "| Méthode | Service juste | Urgences repérées | Fausses alertes | Durée |",
        "|---|---|---|---|---|",
    ]
    for r in rapports:
        lignes.append(
            f"| {r.nom} | {_part(r.services_justes, r.total)} | {_part(r.urgences_reperees, r.urgences)} "
            f"| {_part(r.fausses_alertes, r.ordinaires)} | {r.duree_s:.0f} s |"
        )
    return "\n".join(lignes)


def tableau_par_service(rapports: list[RapportMethode]) -> str:
    """Rappel de chaque service, méthode par méthode."""
    lignes = [
        "| Service | Demandes | " + " | ".join(r.nom for r in rapports) + " |",
        "|---|---:|" + "---:|" * len(rapports),
    ]
    for code in CODES:
        attendues = rapports[0].par_service[code][0] if rapports else 0
        cellules = [f"{r.par_service[code][1]}/{attendues}" for r in rapports]
        lignes.append(f"| {PAR_CODE[code].libelle} | {attendues} | " + " | ".join(cellules) + " |")
    return "\n".join(lignes)


@dataclass
class Accord:
    """Ce que vaut l'accord de deux méthodes sur le service."""

    noms: tuple[str, str]
    total: int = 0
    d_accord: int = 0
    justes_si_accord: int = 0
    justes_a_si_desaccord: int = 0
    justes_b_si_desaccord: int = 0
    urgences: int = 0
    urgences_reperees_par_l_une: int = 0
    ordinaires: int = 0
    alertes_par_l_une: int = 0


def accord(a: RapportMethode, b: RapportMethode) -> Accord:
    """Quand deux méthodes proposent le même service, ont-elles plus souvent
    raison ? Et combien d'urgences repère-t-on en retenant l'alerte de l'une
    OU de l'autre ? Analyse faite sur les tris déjà calculés."""
    if [d.id for d in a.demandes] != [d.id for d in b.demandes]:
        raise ValueError("les deux méthodes n'ont pas trié les mêmes demandes")
    resultat = Accord((a.nom, b.nom), total=len(a.demandes))
    for demande, tri_a, tri_b in zip(a.demandes, a.tris, b.tris):
        if tri_a.service == tri_b.service:
            resultat.d_accord += 1
            resultat.justes_si_accord += tri_a.service == demande.service
        else:
            resultat.justes_a_si_desaccord += tri_a.service == demande.service
            resultat.justes_b_si_desaccord += tri_b.service == demande.service
        alerte = tri_a.urgent or tri_b.urgent
        if demande.urgent:
            resultat.urgences += 1
            resultat.urgences_reperees_par_l_une += alerte
        else:
            resultat.ordinaires += 1
            resultat.alertes_par_l_une += alerte
    return resultat


def tableau_accord(x: Accord) -> str:
    desaccords = x.total - x.d_accord
    return "\n".join([
        f"Accord entre « {x.noms[0]} » et « {x.noms[1]} » :",
        "",
        "| | Demandes | Service juste |",
        "|---|---|---|",
        f"| Les deux proposent le même service | {_part(x.d_accord, x.total)} "
        f"| {_part(x.justes_si_accord, x.d_accord)} |",
        f"| Elles divergent | {_part(desaccords, x.total)} | {x.noms[0]} : "
        f"{_part(x.justes_a_si_desaccord, desaccords)} ; {x.noms[1]} : {_part(x.justes_b_si_desaccord, desaccords)} |",
        "",
        f"Urgent si l'une ou l'autre le signale : {_part(x.urgences_reperees_par_l_une, x.urgences)} des urgences "
        f"repérées, {_part(x.alertes_par_l_une, x.ordinaires)} de fausses alertes.",
    ])


def details(rapport: RapportMethode) -> str:
    lignes = [f"### {rapport.nom}", ""]
    if rapport.urgences_manquees:
        lignes.append("Urgences manquées :")
        lignes += [f"- {d.id} ({d.service}) : {d.texte}" for d, _ in rapport.urgences_manquees]
        lignes.append("")
    if rapport.alertes_en_trop:
        lignes.append("Fausses alertes :")
        lignes += [f"- {d.id} : {d.texte}" for d, _ in rapport.alertes_en_trop]
        lignes.append("")
    if rapport.erreurs_service:
        lignes.append("Erreurs de service (attendu → proposé) :")
        lignes += [
            f"- {d.id} {d.service} → {t.service} : {d.texte}" + (f" [{t.detail}]" if t.detail else "")
            for d, t in rapport.erreurs_service
        ]
        lignes.append("")
    if rapport.justifications_retirees:
        lignes.append(f"Justifications retirées (absentes du message) : {rapport.justifications_retirees}")
    return "\n".join(lignes)
