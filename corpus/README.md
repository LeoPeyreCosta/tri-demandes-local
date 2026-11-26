# Corpus d'évaluation

Demandes fictives adressées à une mairie, écrites pour l'occasion et
annotées à la main : service destinataire et urgence.

## Données fictives

Les personnes, les adresses et les situations sont inventées. Les organismes
publics cités (CAF, ANTS, ANTAI, Éducation nationale) le sont dans leur rôle
générique, pour annoncer qu'une demande ne relève pas de la mairie.

## Trois sous-corpus

| Fichier | Demandes | Urgentes | Rôle |
|---|---:|---:|---|
| `developpement/demandes.jsonl` | 91 | 21 | mise au point ; sert aussi d'exemples à la méthode « plus proches voisins » |
| `controle/demandes.jsonl` | 54 | 15 | écrit et annoté après le gel du code, évalué tel quel |
| `controle-2/demandes.jsonl` | 36 | 11 | second contrôle, écrit après l'analyse de l'accord entre méthodes, évalué une seule fois |

Le second contrôle sert à vérifier, sur des demandes nouvelles, l'analyse de
l'accord entre les voisins et le modèle, pensée après avoir vu le premier.

Les chiffres du développement sont optimistes pour le modèle de langue : la
description des services lui a été précisée après une première mesure sur ce
corpus. Les mots-clés, eux, ont été écrits avant le corpus et jamais
retouchés.

## Format

Une demande par ligne (JSONL) :

```json
{"id": "dev-021", "service": "VOIRIE", "urgent": true, "texte": "Un énorme trou s'est formé sur la chaussée…"}
```

`note` (facultatif) explique un choix d'annotation discutable.

## Guide d'annotation

**Services.** Ceux de [`src/aiguilleur/services.py`](../src/aiguilleur/services.py) :

| Code | Service |
|---|---|
| `ETAT_CIVIL` | État civil et citoyenneté |
| `URBANISME` | Urbanisme |
| `VOIRIE` | Voirie, éclairage et espaces verts |
| `DECHETS` | Collecte des déchets |
| `EDUCATION` | Écoles, cantine et périscolaire |
| `SOCIAL` | Action sociale (CCAS) |
| `TRANQUILLITE` | Tranquillité publique et police municipale |
| `VIE_LOCALE` | Associations, sport et culture |
| `AUTRE` | Autre ou hors compétence de la mairie |

Règles :

- **le service qui doit agir en premier.** Si une demande en contient deux,
  la principale l'emporte ;
- **la nature du problème, pas le lieu.** Des tags sur le mur d'une salle
  municipale vont à la voirie (propreté), un dépôt de produits chimiques
  derrière une école à la collecte des déchets ;
- **un danger reste dans son service.** Un trou dans la chaussée ou un feu
  de signalisation en panne relèvent de la voirie, même s'ils sont
  dangereux ; la police municipale traite les comportements (bruit,
  stationnement, bagarre) ;
- **hors compétence → `AUTRE`.** Impôts, CAF, carte grise, remplacement
  d'un enseignant (Éducation nationale), employeur, fibre, fuite de gaz
  (secours et distributeur), remerciements.

**Urgence.** La définition est celle de `DEFINITION_URGENCE`, dans le même
fichier : danger pour la sécurité des personnes, personne vulnérable en
difficulté, ou délai qui expire dans les deux jours. Le mot « URGENT » écrit
par l'usager ne suffit pas : trois demandes du développement le portent sans
être urgentes.

**Cas limites.** Quelques annotations se discutent : un bâtiment privé qui
menace de s'effondrer (urbanisme, procédure de mise en sécurité, ou voirie,
puisque les pierres tombent sur le trottoir ?), un chien agressif près d'une
école (urgent ou non ?). Les choix les moins évidents portent une `note`.
Sur un corpus de cette taille, chaque demande pèse environ un point de
pourcentage : un écart de un ou deux points entre deux méthodes ne veut rien
dire.
