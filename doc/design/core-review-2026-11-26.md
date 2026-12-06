# Revue du noyau : threads, horloge, planificateur, caches (2026-11-26)

Revue en lecture seule, demandée après des scintillements en vue fixe. Menée par un agent (Sonnet) sur `src/core/jobs`,
`src/core/time`, `src/runtime`, `src/render/lux/graph`, `src/render/pathlight/pathlight_sky`, `src/voxel/light/bake`,
`src/render/lux/temporal`. **Ce que dit le rapport n'a pas été vérifié ligne par ligne par moi, sauf là où c'est écrit**
dans la colonne « statut ». Aucun code n'a été changé sur la foi du seul rapport.

## Verdict

- **Pas de course de données dans `JobPool`** : `total` et `grain` sont écrits pendant que les workers sont parqués,
  ordonnés par l'envoi sur le canal ; le curseur est atomique ; `run` attend les `helpers` rapports ; le découpage ne
  dépend que de `count` et `grain`. Les kernels lus n'écrivent que leurs lignes.
- **Pas de mélange d'horloges, de dérive ni de saut dans `src/core/time` et `src/runtime`** (nanosecondes entières).
- **`src/render/lux/graph` (`LuxScheduler`, `LuxCache`) n'est utilisé par aucun programme** : ses constats sont latents.
- Aucun code de rendu sous `src/render` ne lit l'horloge murale. La seule lecture murale qui commande une décision
  visible est `budget.endFrameSplit(nowNanos() - began, …)` du régulateur de résolution (dusk, lumen).

## Constats, par ordre de vraisemblance sur une vue fixe

| # | Constat | Où | Statut |
|---|---|---|---|
| 1 | Le cache de lumière des faces est renouvelé tous les 16 passes (époque `phase / 16`), parce que l'horloge d'animation change à chaque passe ; une entrée « plate » (faces à plus de ~83 blocs) dépend du pixel qui l'a demandée en premier | blockland : `mc_session.axle:725-731`, `pathlight_facecache.axle:123-126`, `mc_worker.axle:318-322` | **blockland seulement, non vérifié**. Test proposé : `faceStagger` change d'époque exactement tous les 16 pas ; `pointLight` à deux endroits d'une même face donne deux valeurs stockées pour une seule époque |
| 2 | Les frames de relight n'écrivent que `hdr`, pas l'historique : tous les 24 relights l'image revient en arrière | blockland : `mc_session.axle:680-698`, `mc_frame.axle:968-995` | blockland, non vérifié (l'amplitude est inconnue) |
| 3 | `set()` éclaire la terre avec le dôme du temps d'avant, `glide()` avec le nouveau : la lumière lointaine dépend de l'historique des appels | `pathlight_sky.axle:448-481, 504-521` | non vérifié ; touche dusk, lumen, blockland. Test : `set(0.5)`, `set(0.9)`, lire la vue sous l'horizon, rappeler `set(0.9)` : doit être égal |
| 4 | Le fondu des ombres cuites reste sur l'ancienne ombre pour une section recuite après l'arrêt du soleil, et dépend du nombre de threads | blockland : `render_bake.axle:360-407, 600` | blockland, non vérifié |
| 5 | Un pool suspendu fait tourner l'image entière dans un seul chunk : l'image diffère de celle du pool parallèle | blockland : `mc_session.axle:943-945`, `mc_frame.axle:451` | blockland, non vérifié ; viole le contrat de `kernel.axle` |
| 6 | L'exposition automatique suit une image bruitée qui converge, et n'adapte que sur les frames dessinées | `pathlight_post.axle:247-292` | **mesuré pour dusk** : l'exposition bouge de 0,02 % par frame en vue fixe, pas une cause de scintillement là |
| 7 | Le régulateur change la taille de l'image sur des mesures de temps réel | `lux_budget.axle:77-124`, dusk `window.axle:188-203` | partiellement traité : plancher du régulateur 0,2 → 0,5 de la fenêtre (256 × 144 était un flou) ; l'hystérésis n'a pas de test d'alternance 15/17 ms |
| 8 | L'horloge d'animation est un `f32` qui accumule `dt` : elle cesse d'avancer vers 3 jours, et arrondit chaque pas de quelques % dès 16 000 s | dusk et lumen `window.axle`, blockland `mc_app.axle:559, 622` | **corrigé pour dusk et lumen** (somme en f64, cast à la lecture), testé (`lxsClock`) ; blockland non touché |

## Plus bas

- `LuxScheduler`, couches à tranche unique : `consider()` monte la version avant que le cache ne soit échangé (`swapIfDue`),
  donc un consommateur sans `LUX_IN_FRAME` tourne sur l'ancienne génération et ne repasse jamais. Latent. Test proposé :
  couche A (tranche unique) alimente B ; écrire 1.0 dans A à la frame où le soleil avance ; B doit lire 1.0 à la suivante.
- `LuxKey` : le soleil n'entre que par un pas de 1/1440 de jour alors que `LuxView.sun` est continu ; `sunBlend` est le
  remède prévu, rien n'en impose l'usage.
- `SkyBaker`/`glide` : les disques du soleil et de la lune suivent `dayTime` tout de suite, la grille de rayonnement et le
  dôme avec 2,5 s de retard : le ciel saute toutes les 2,5 s et les disques ne collent pas à la grille. La poignée de main
  entre threads est correcte (état atomique écrit après le dôme).
- Table de faces sans sondage : deux faces sur un même emplacement s'évincent à chaque frame.
- Le test de bornes `index % p.cycle` : **corrigé** (`luxuPhase`).

## Ce que cette revue a laissé de côté, et ce qui l'a complétée

La revue a surtout lu blockland. Les scintillements de dusk avaient d'autres causes, trouvées par la mesure (handbook 3.16
§6) : historique refusé par un test de distance sur les bords et les murs vus de biais, bloom pris de l'image calculée,
ondulation en `1 / cap` d'une moyenne exponentielle à cycle de 16, historique refusé sur le bord de l'image, mémoire trop
longue pour la mer en mouvement. Aucune ne figurait dans le rapport : **un défaut de lumière se trouve en mesurant une
série d'images, pas en lisant le code.**
