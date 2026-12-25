# Enveloppes

Imprime des enveloppes C6 (162 × 114 mm) à l'écriture manuscrite, à partir d'un CSV.
Fonctionne hors ligne, sur macOS et Linux.

## Installation

Il faut Python 3.9 ou plus récent (sur Mac : `xcode-select --install`).

```sh
sh install.sh
```

## Utilisation

```sh
.venv/bin/python enveloppes.py adresses.csv
```

Le dossier `sortie/` contient un PDF par enveloppe et `toutes.pdf`, qui les réunit.
Chaque exécution remplace les PDF précédents.

| Option | Défaut | |
|---|---|---|
| `--font` | `caveat` | ou `la-belle-aurore`, `nothing-you-could-do` |
| `--size` | selon l'écriture | en points |
| `--x`, `--y` | `70`, `54` | position en mm, depuis la gauche et le haut |
| `--align` | `left` | ou `center` |
| `--ink` | `blue` | ou `black` |
| `--out` | `sortie` | dossier de sortie |
| `--test` | | ajoute un cadre et une règle de 100 mm |

## CSV

```
Nom;Rue;Numéro;Code postal;Localité
Bonne maman;Rue des Exemples;12;1000;Bruxelles
Tante Zoé;;;;
```

Dans Excel, enregistrez au format **CSV UTF-8**. Le séparateur peut être `;` ou `,`.
Sans adresse complète, seul le nom est imprimé : le reste s'ajoute à la main.

## Impression (Aperçu, macOS)

1. Générez une page de test : `.venv/bin/python enveloppes.py --test`
2. Ouvrez `sortie/toutes.pdf`, puis **Fichier > Imprimer**.
3. Format de papier **Enveloppe C6**, échelle **100 %**, sans « Ajuster à la taille ».
   Si C6 n'est pas proposé, créez un format personnalisé de 114 × 162 mm.
4. Imprimez une page : la règle doit mesurer exactement 100 mm.

## Tests

```sh
.venv/bin/pip install pytest pypdf
.venv/bin/python -m pytest
```

## Licences

Code : MIT. Polices : SIL Open Font License (textes dans `fonts/`).
