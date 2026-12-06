# Axle : limites, frictions et sources de fuites rencontrées dans ludax (2026-11-26)

Ce rapport recense tout ce qui, dans le langage ou le compilateur Axle, oblige ludax à écrire du code plus long, plus
lent, plus fragile ou qui fuit. Pour chaque point : la limite, les preuves (fichier:ligne), ce que le code est forcé de
faire, ce que ça coûte, et l'identifiant quand il existe (F-n de `AXLE_COMPILER_FINDINGS.md`, §n du ledger
`axle/.claude/roadmap/bugs.md`, code d'erreur E0nnn).

**Méthode.** Deux explorations en lecture seule (le moteur `src/` et ses docs ; les programmes `examples/`, `games/`,
`tests/`, `tools/`), recoupées à la main ; les points marqués **mesuré** ont été mesurés dans cette session (build,
IR, `AXLE_OWNERSHIP_AUDIT`, `--alloc-stats`, mémoire du processus) ; **à vérifier** signale une déduction du code ou d'un
commentaire, pas une observation. Compilateur : `axle 0.23.0`. Beaucoup de commentaires du code citent encore Axle
0.18.3 (15 endroits dans `src/`) : rien ne dit si ces bugs existent toujours en 0.23 ; ils sont listés en §9.

Sommaire : 1 mémoire et propriété · 2 threads · 3 types, génériques, traits · 4 nombres et littéraux · 5 syntaxe ·
6 noms et modules · 7 performance et code généré · 8 outillage · 9 citations périmées · 10 dette de ludax révélée au
passage · 11 ce qu'il faudrait au compilateur, par priorité.

---

## Les dix points qui coûtent le plus

| # | Limite | Coût constaté | Id |
|---|---|---|---|
| 1 | Un champ tableau dont la valeur sort de l'objet (littéral de struct, accesseur gardé) n'est **jamais libéré** quand on le remplace, sans avertissement | dusk : +150 Mo à chaque palier du régulateur, 900 Mo en jeu ; contournement par objets propriétaires dans 4 classes | §862, **mesuré** |
| 2 | Un `JobPool` est lié à un seul kernel pour sa vie (une classe ne peut pas être rangée dans un champ de type trait) | dusk tourne avec **73 threads** (3 pools de 23 + le ciel) ; kernels-répartiteurs à `enum` d'étapes partout | E0709, **mesuré** |
| 3 | Un `Shared<T>` atteint seulement par un argument de lancement de type trait est compté sans atomiques | corruption mémoire (« strong count underflow ») ; fonction morte pour guider le compilateur | F10 |
| 4 | Pas de destructeur déterministe ni de `finally` utilisé : fermeture à la main | fuite d'un descripteur de fichier sur erreur (`DataFiles.read`) ; 366 `.close()` à la main | — |
| 5 | Nos conteneurs génériques refusent `string` et les classes | interneurs, tableaux parallèles, 15 boucles de croissance recopiées à la main | E0513, `unsupported` |
| 6 | Un littéral flottant est un `f64` à côté d'un `f32` | 3 300+ `(x as f32)` dans les programmes, 419 dans le moteur | — |
| 7 | Les indices de tableau veulent un `i64` | 2 200+ casts `[... as i64]` | — |
| 8 | Une struct construite ou rendue à chaque tour d'une boucle chaude n'est pas gardée en registres | −17 % sur la marche de rayons ; paramètres de sortie imposés malgré la règle de style | F14 |
| 9 | Chaque division flottante a un garde de piège ; chaque accès un contrôle de bornes | 110 gardes dans la marche de rayons, 41 contrôles de bornes | F3, F4 |
| 10 | `--target-cpu` et `--codegen-units` hors du fichier projet ; `-O 1` par défaut 3 à 4 fois plus lent | −18 % laissés sur la table ; chaque paquet doit épingler `opt-level = 3` | F1 |

---

## 1. Mémoire et propriété

### 1.1 Un champ remplacé n'est libéré que si sa valeur n'est jamais sortie de l'objet (§862) — **mesuré**

**La limite.** Le plan de champ de `drop_insertion` (`axle/crates/2-sema/axle_sema/src/hir_passes/memory/drop_insertion/fields/field_plan.rs`, condition 3) écarte pour **tout le programme** un champ dont la valeur est « aliasée dehors » quelque part : rangée dans un littéral de struct, rendue par un accesseur dont le résultat est gardé, liée dans une fonction qui écrit le champ, passée en argument déplacé. Chaque stockage dans ce champ est alors classé `Leaked { DisplacedValueShared }` et l'ancien tableau reste en mémoire. Rien ne prévient l'auteur. La cause de fond : une struct se copie, chaque copie tient le tableau, et l'analyse ne suit pas les copies.

**Preuves.**
- Repro : `tools/axle_repro/shared_field_leak/src/main.axle` (en-tête l. 1-8, `planes()` l. 40-41 : `return Planes { data: self.lent };`). Pic à 1 109 Mo pour 30 remplacements de 40 Mo ; 77 Mo pour le même champ sans le littéral.
- dusk avant correctif : `LumenFrame.fit` ne libérait que `drawn` ; `hdr`, `cur`, `alb`, `pos`, `sid` et les deux `FrameSet` étaient stockés sans `__axle_runtime_huge_free` (IR). Sortie de l'audit : `LumenFrame.fit leaves the site … Leaked { reason: DisplacedValueShared }`, pareil pour `LumenPost.fit` et `LuxUpscale.fit`. Sonde de croissance : 750 / 1 395 / 2 167 Mo de pic pour 1 / 8 / 16 paliers.
- Entrée ouverte : §862 dans `axle/.claude/roadmap/bugs.md`.

**Ce que le code est forcé de faire.** Ranger les tampons qui grandissent dans une petite classe propriétaire et remplacer l'objet entier (l'ancien objet, lui, est libéré avec ses tableaux) :
- `examples/rendering/dusk/src/render/frame.axle` : `FramePictures` (l. ~222-265) et `FrameHistories` (l. ~271) ;
- `src/render/pathlight/pathlight_post.axle` : `PostPlanes`, `PostDisplay` (l. ~109-140) ;
- `src/render/lux/temporal/lux_upscale.axle` : `LuxuHistory` (l. ~48-64).

Après correctif : 653 / 635 / 635 Mo pour 1 / 8 / 16 paliers.

**Coût.**
- Une indirection de plus partout : `self.pics.hdr` au lieu de `self.hdr`.
- Une règle invisible : ne jamais lier l'objet propriétaire lui-même à une variable locale. `frame.axle`, `pictureBytes` le rappelle en commentaire : « a local naming the owner would count as its value leaving the frame ».
- Toute nouvelle classe qui grandit est un piège tant que la règle n'est pas connue.

**À vérifier ailleurs.** `src/sim/fluid/fluid_pool.axle:121-129`, `grow` fait `self.px = FluidPool::widen(self.px, used, room)` pour 8 tableaux. L'ancien tableau sort en argument (emprunté, pas `own`), donc il tombe peut-être sous la même règle.

**À faire côté compilateur.** Au minimum, un avertissement sur le stockage qui nomme la sortie qui a disqualifié le champ. Mieux, restreindre la condition 3 aux sorties qui peuvent survivre au stockage, comme `AccessorViews` le fait déjà pour les accesseurs.

### 1.2 Libérer explicitement : `drop x;` existe, mais le code ne s'en sert pas ; pas de `shrink`

- **Correction.** La première version de ce paragraphe affirmait qu'il n'existe aucun `free` ni `drop` appelable. C'est faux :
  l'instruction `drop x;` existe en Axle 0.23.0. Vérifié par un programme d'essai (compile et s'exécute) sur un tableau
  (`drop a;`, puis `a = new f32[2];`), sur une instance de classe, et sur un champ (`drop self.buf;` puis
  `self.buf = new f32[n];`).
- **Ce qui n'est pas vérifié.** Si `drop self.champ;` avant le remplacement évite la fuite du §1.1 (§862) : l'essai
  ne mesurait pas la mémoire. À mesurer avant de remplacer les classes propriétaires par `drop`.
- **Ce qui reste vrai.** Aucun de nos conteneurs ne rétrécit (`src/core/collections/vec.axle:4-5`, « never shrinks by
  itself »), et le code du dépôt n'écrit aucun `drop x;` : la mémoire est rendue en recréant l'objet.
  - `src/voxel/light/world.axle:191-193`, `releaseFlood()` recrée tout le `VoxLightFlood` pour rendre les 315 Mo de ses plans.
  - `VoxelGrid.trim()` (`src/voxel/light/grid.axle`) recopie toutes les grilles dans des tableaux plus petits : 7 Mo rendus
    sur la grille de dusk.
- Le seul `drop()` du moteur sous forme de méthode est celui d'`Arena` (`src/core/mem/arena.axle:42-46`).

### 1.3 Pas de destructeur déterministe pour les ressources ; `defer` peu utilisé — **vérifié**

- **La règle.** Un fichier, un pool ou une fenêtre ne se ferment que si l'appelant appelle `close()`. On en compte 366 dans les programmes (158 dans `tests/src`, sans aucun `defer`) et une vingtaine de méthodes `close()` dans `src/`.
- **Fuite réelle.** `src/data/files.axle:18-34`, `DataFiles.read` ouvre un `FileInputStream`, boucle sur `readBytes` (qui peut lever `IOException`) et n'appelle `stream.close()` que sur le chemin heureux. Aucun `try`/`finally` ni `defer` : le descripteur fuit sur erreur.
- **Chemins sans `defer` dans dusk.** `app/headless.axle` (fins de `run` et `map`) et `app/measure.axle` (fins des modes) font `surface.close(); session.close();` à la fin, si bien qu'un retour anticipé laisse fuir les threads et les tampons. `app/window.axle:141-148` utilise bien `defer`.
- `tests/src/render_cpu_support.axle:4-5` : « a caller that forgets `close` leaks its worker threads ».
- `profiler.begin/end` est apparié à la main à 32 endroits (`src/core/profile/profiler.axle`).
- **Correction (mesurée plus tard dans la journée).** Le compilateur a déjà un diagnostic pour ça : **E0511**, « Resource `x` implements `Closeable` but no `close()` call is visible on this path ». Il attrape l'oubli de `close()` sur un chemin visible, pas un `close()` sauté par une exception (`DataFiles.read` y échappe : la fermeture est sur le chemin heureux seulement) ni une ressource fermée trop tard. Ce qui manque : des destructeurs déterministes, ou un `defer` imposé par le diagnostic.

### 1.4 Conteneurs génériques sans `string` ni classes ; croissance recopiée à la main

- **La limite.** Nos conteneurs génériques refusent `string` à la compilation (`match type T { string => unsupported … }`, dans `src/core/collections/vec.axle:29-32` et `:38-41`, `map.axle:53`, `ring.axle:20`, `slab.axle:30`), parce qu'un `T[]` générique de chaînes subissait une double libération à la croissance (cité en 0.18.3, voir §9). Une classe ne tient pas non plus dans `Vec` (`Vec<LuxCache>` échoue dans `Vec.getOr`, E0513, handbook `render/12-lux-layers.md:144`).
- **Ce que le code est forcé de faire.**
  - **Chaînes.**
    - `StringInterner` (`src/core/id/string_id.axle:3-9`) et `StringMap` (`src/core/collections/string_map.axle:1-8`), qui reposent sur `ArrayList<string>` de la bibliothèque standard.
    - Des tableaux parallèles au lieu d'un tableau d'enregistrements (`src/core/log/memory.axle:8-19`).
    - Un document JSON fait de tableaux parallèles, dont un `JsonValue` est un indice (`src/data/json/json_doc.axle:3-7`) : « Axle cannot keep a tree of classes in a container ».
    - `GraphIssues` à capacité fixe (`src/render/graph/graph_types.axle:3-6`).
    - Le générateur de blockland garde ses noms comme décalages dans le texte source (`games/blockland/src/gen/gen_lists.axle:4-6`, `GenInts`, `GenFloats`).
  - **Classes.** Chaque propriétaire refait sa croissance de `T[]` à la main :
    - dans le moteur : `image_assets.axle:20-60`, `scene_assets.axle:5-52`, `vfs.axle:29,57`, `vfs_archive.axle:73,163`, `voxel/world/store.axle:26,99`, `region.axle:56,118`, `loader.axle:29-33`, `world.axle:43,183` ;
    - dans les programmes : `games/stardrift/src/sim/pool.axle:1-15` (`Pool<T>`, refait faute d'arène fixe dans ludax).
  - **Recopies élément par élément.** Une bonne vingtaine de boucles de croissance `for (i of 0..used) { bigger[i] = self.x[i]; }` dans le moteur et 145 dans les programmes : aucun `memcpy` pour un `T[]` générique (`vec.axle:183-186` le dit). `bytesCopy` (memcpy) n'existe que pour les octets. `src/data/files.axle:26-31` recopie même octet par octet avec `push`, alors que `ByteBuf.pushRange` existe.
- **Coût.** Du code de croissance dupliqué dans une quinzaine de fichiers, des copies plus lentes qu'un `memcpy`, et des structures moins lisibles (tableaux parallèles, indices au lieu de références).

### 1.5 Les chaînes : copie par `+ ""`, interneurs qui ne libèrent jamais

- **La copie d'une chaîne empruntée** à une liste ou à `argv` se fait par `+ ""` : 27 endroits dans `src/` et une quinzaine dans les programmes. Exemples : `examples/rendering/dusk/src/app/options.axle:470`, `games/blockland/src/world/mc_saves.axle:56,81,89`, `src/core/log/memory.axle:49-50`.
  - `CLAUDE.md` parle d'une fonction `fresh` qui n'existe pas (voir §10).
- **Coût.** Une allocation par lecture. Le journal en mémoire alloue deux chaînes par entrée (`src/core/log/memory.axle:46-50`) alors que son en-tête dit que la journalisation n'alloue pas.
- **Rétention.** Un interneur ne libère jamais ses textes (`src/core/id/string_id.axle:5`). Une clé retirée d'un `StringMap` garde son texte (`string_map.axle:7-9`).

### 1.6 Écrire dans un tableau à travers un champ ne compte pas comme écrire le paramètre (F12), ce qui pousse à un aliasing risqué

- `examples/rendering/dusk/src/app/session.axle:~640` : `self.frame.post.out = pixels;`. Le post écrit ses mots directement dans les pixels de la fenêtre, ce qui évite une copie de 2 millions de mots par frame (0,8 ms en 1080p).
  - Le paramètre `pixels` n'est pas `mut`, parce que le compilateur ne voit pas l'écriture à travers `post.out` (F12, l. ~624).
- **Risques.**
  - Rien ne garantit que `pixels` vive plus longtemps que `post`.
  - Ce stockage d'un alias disqualifie `out` au sens du §862. Le `out` que le post s'était alloué à la construction (taille d'origine) n'est donc jamais libéré, et une croissance de la fenêtre peut en refaire un, qui fuira à son tour.
- lumen fait la copie à la place (`examples/rendering/lumen/src/app/session.axle:471-476`).

### 1.7 L'audit de propriété mêle le bruit au signal — **mesuré**

- `AXLE_OWNERSHIP_AUDIT=1` liste aussi des stockages de **scalaires** comme `Leaked { DisplacedValueShared }`. Par exemple `LumenEnv.setTime`, qui n'écrit que des `f32`, ou `LumenSession.bakeNextSlice`, qui écrit des `i32`.
- Ces lignes n'ont aucun type ni nom de champ : `Field(SelfRecv, 6)`, `HirNodeId(256525)`. Il faut donc reconstruire à la main quel champ est concerné, puis lire l'IR pour savoir si un tableau fuit vraiment.
- `--alloc-stats` ne donne qu'un bilan à la sortie. Il n'y a ni pic, ni ventilation par site d'allocation, ni état vivant à un instant donné. J'ai dû écrire le rapport `--memory` de dusk pour savoir qui tient quoi.

---

## 2. Threads et concurrence

### 2.1 Un pool par kernel, et donc trois pools dans un seul programme — **mesuré**

- **La limite.** Une classe ne peut pas être rangée dans un champ de type trait (E0709), et une entrée de thread ne peut être ni générique ni une fermeture. `JobPool` remet donc le kernel aux workers une fois pour toutes, à leur démarrage (`src/core/jobs/pool.axle:12-18`, « A pool is bound to one kernel for its life … make the kernel a dispatcher with a `mode` field »).
- **Ce que le code est forcé de faire.**
  - **Un pool par sorte de travail.** dusk a :
    - le pool de la session, dont le kernel est le frame ;
    - celui du baker voxel (`src/voxel/light/bake.axle:314`) ;
    - celui du ciel (`src/render/pathlight/pathlight_sky.axle:400`), plus le thread de cuisson du ciel (`SkyBaker`, l. ~233-262).

    Total mesuré : **73 threads vivants** en régime établi, contre 7 avec `--threads 1`. La mémoire n'en souffre presque pas (106 → 109 Mo), mais c'est 3 fois trop de threads.
  - **blockland** a au moins trois pools : `app/mc_session.axle:281`, `render/render_view.axle:260`, `render/render_bake_run.axle:63`. Il y ajoute ses threads d'entrées-sorties (`world/mc_pipeline.axle:243-252`) et le thread du ciel. Sa doc parle de 77 threads (`games/blockland/doc/MINECRAFT.md:161`).
  - **Des kernels-répartiteurs** à `enum` d'étapes, dont chaque bras ne fait que transmettre un appel :
    - `examples/rendering/dusk/src/render/frame.axle`, `LumenStage` à 10 variantes et `runRange` en `match` ;
    - `src/sim/fluid/fluid_runner.axle:28-157`, `FluidStage` ;
    - `src/sim/fluid/hydro_runner.axle:25-50`, `HydroStage` ;
    - `src/voxel/light/bake.axle:121-206`, un `mode : i8` brut, sans même un `enum`.
  - **Recréer le pool** pour le mettre en pause (`suspend`/`resume`) : `pathlight_sky.axle:436-445`, `render_view.axle:269-276`, `render_bake_run.axle:67-74`, `mc_session.axle:300-317`. `resume` rappelle `shutdown()` sur un pool déjà arrêté.
  - `src/render/cpu/cpu_renderer.axle:116-121` démarre un thread pour l'arrêter aussitôt quand `workers = 0`.
- **Coût.**
  - Des threads en trop, qui ont fait chacun leur protocole de réveil.
  - Partager un seul pool demanderait que le programme connaisse les kernels concrets du moteur, ce qui inverse les dépendances.
  - Le protocole porte-canal de `JobPool` est réécrit à la main pour le ciel (`pathlight_sky.axle:196-260`).
- **À faire côté compilateur.** Des champs de type trait qui tiennent une classe, ou un `Shared<dyn RangeKernel>` qu'on puisse passer dans un canal. Un pool pourrait alors recevoir un kernel à chaque `run`.

### 2.2 Compteurs non atomiques à travers un argument de lancement de type trait (F10)

- **La limite.** L'analyse `thread_locality` marque comme confiné à un thread un `Shared<T>` qui n'est atteint que par un argument de `Thread::run` typé par un trait. Ses compteurs deviennent alors des `load`/`add`/`store` ordinaires, et des compteurs perdus finissent en « shared refcount: strong count underflow » ou en segfault.
- **Preuves.**
  - Repro : `tools/axle_repro/shared_trait_race/src/main.axle`, avec `trait Job` (l. 9), `Thread::run(worker, self.gate, job)` (l. 55) et 30 millions de retain/release.
  - Le contournement est une fonction jamais appelée qui ne sert qu'à montrer le type au compilateur : `games/blockland/src/app/mc_env.axle:218-239` (`mcEnvCrossesThreads`, `mcEnvNothing`). Il faut le vérifier avec `grep -c "rc.dec.* = add i32" out.ll`, qui doit donner 0 (`games/blockland/doc/RENDERER.md:140-143`).
- **Exposés.** Cinq kernels du moteur tiennent un `Shared` et tournent sur un pool : `render/cpu/cpu_kernel.axle:76`, `sim/fluid/fluid_runner.axle:62-63`, `sim/fluid/hydro_runner.axle:47-48`, `voxel/light/bake.axle:122-124`, `voxel/world/loader.axle:29`. Le seul autre contournement du moteur est un emprunt dans `src/voxel/light/trace.axle:22-26` : « Borrowing costs no count at all ».
- **dusk.** Son IR en `-O 3` ne contient que 6 décréments non atomiques, tous dans des constructeurs et destructeurs, aucun sur un chemin de thread (**mesuré**). Il n'est donc pas touché aujourd'hui, mais sans la moindre garantie.
- **Coût.** Une correction qui repose sur du code mort que le compilateur lit, et un contrôle par grep de l'IR à refaire à chaque build.

### 2.3 Un thread ne peut garder qu'un objet dont il tient un compteur (E0509)

- `examples/water/cascade/src/window_feed.axle:10-12` : le kernel doit être un objet `Shared` à côté du pool, puisqu'un flux qui serait lui-même le kernel serait tenu par les threads qu'il possède.
- `games/blockland/src/world/mc_pipeline.axle:22-24` et `:239-262` : `start(mut pipe : Shared<McPipeline>, …)` prend le handle partagé au lieu de `self`. Les threads sont créés en deux temps : un `new Thread[1]` provisoire, remplacé ensuite par le vrai tableau, puis `launch`.

### 2.4 Un refus de démarrer un thread passe sous silence

- `src/core/jobs/pool.axle:99-104` attrape `IllegalStateException`, puis équilibre à la main un `CountDownLatch` dimensionné pour `n` workers.
- `games/blockland/src/world/mc_pipeline.axle:255-262` continue avec moins de threads.
- La capacité perdue n'est ni une erreur ni signalée.

---

## 3. Types, génériques, traits

| Limite | Preuves | Ce que le code fait à la place | Id |
|---|---|---|---|
| Une classe ne va pas dans un champ de type trait | `src/core/jobs/pool.axle:12`, `src/core/log/sink.axle:4-5`, `src/runtime/game_module.axle:5-7`, `src/data/vfs/vfs_mount.axle:4-7`, handbook `render/15-view-layers.md:23-24` | `Logger<S : LogSink>` et `GameLoop<M>` génériques au lieu d'un champ ; `VfsMountKind` fermé avec une seule classe qui fait des `match` ; des couches de vue en `enum` au lieu d'objets trait | E0709 |
| Un trait doit avoir un implémenteur dans la bibliothèque, sinon on ne peut pas s'en servir comme type de paramètre | `src/core/jobs/kernel.axle:24-36` (`NoopKernel`), `src/runtime/game_module.axle:27-30` (`CountingModule`) | des classes factices livrées avec la bibliothèque | E0605 |
| Pas de littéral d'une struct générique | `src/core/id/entity_id.axle:4-6` | un seul `EntityId` non typé, pas de `Handle<T>` | 0.18.3 |
| Littéral partiel de struct peu sûr | `src/render/lux/graph/lux_layer.axle:54-62` | chaque champ écrit à la main dans une fabrique | F9 (E0017) |
| Une struct déclarée plus bas dans le même fichier ne se construit pas par littéral, ce qui casse aussi `pub(file)` entre classes du fichier | handbook `render/13-dusk.md:287`, `AXLE_COMPILER_FINDINGS.md` F13 | déclarer avant usage ; fonctions libres déclarées en tête | F13 (E0016) |
| Pas de conversion d'un entier en `enum` | `games/blockland/tools/mc_gen/gen_blocks.py:105-115` | une table générée de 1 168 lignes `all[i] = McBlock::X;` (`src/gen/mc_block_lookup.axle`, 1 180 lignes) | — |
| `own` sur un paramètre public force l'appelant à renoncer à sa valeur | `src/core/collections/vec.axle:183-189`, `map.axle:194-199` | toute méthode publique recopie (`let held : T = v; self.store(i, held);`), même pour un `i32` | — |
| E0283 désigne trois règles différentes | `CLAUDE.md` (une méthode `self` qui appelle une méthode `mut self`), handbook `history/2026-11-optimisation.md:134` (39 signatures de blockland), F12 (écriture vectorielle via paramètre) | il faut deviner quelle règle a frappé | E0283, E0281 |
| Pas de surcharge de fonction | `src/core/math/scalar.axle:3-4` | des jumelles `f64` suffixées `D`, et 9 fichiers `src/core/math/d*.axle` générés par `tools/gen_math_f64.sh` (regex Perl : un renommage manqué reste silencieusement `f32`) | — |
| `min`, `max`, `abs` n'existent qu'en `f32` dans ludax, et le langage n'a pas d'opérateur générique | `src/core/math/scalar.axle:71-157` | `minI`, `maxI`, `clampI` appelés 121 fois ; des copies de plus dans les programmes : `games/bastion/src/sim/intmath.axle:4-7`, blockland `feat_gen.axle:260`, `feat_ore.axle:235`, `feat_sample.axle:187`, `feat_tree.axle:903,910`, `gen_aquifer.axle:561`, `gen_surface_run.axle:508,515` (préfixées contre les collisions) ; et des ternaires (`lux_upscale.axle`, cette session) | — |

---

## 4. Nombres et littéraux

### 4.1 Un littéral flottant à côté d'un `f32` est un `f64` — **vérifié**

- **Ce qui casse.** `s.fog = s.fog > 0.0 ? 0.0 : 1.0` échoue sur un champ `f32` : « Cannot assign f64 to a slot of type f32 », dans `examples/rendering/dusk/src/app/window.axle`, cette session. `x * 0.5` et `1.0 / x` dans un `let` échouent pareil.
- **Ampleur.** On compte 419 `(N as f32)` dans `src/` (39 rien que dans `pathlight_post.axle`) et 3 313 dans les programmes (211 dans `fluidview/src/water/water_shade.axle`, autant dans `ground_soil.axle`).
- **Contournements.** `src/render/lux/simd/lux_simd.axle:9-10` : « A splat of a literal needs an `f32` binding first ». Les constantes typées de `core/math/scalar` existent aussi pour ça.
- **Coût.**
  - Du bruit à chaque ligne de calcul.
  - Le risque d'un calcul `f64` silencieux là où le cast a été oublié dans un `let` typé.
  - `CLAUDE.md` et `scalar.axle:6-7` répètent la règle sans dire où elle s'applique exactement : un littéral passe en argument (`max(z, 0.0)`) et dans un `let x : f32 = 0.5`, mais pas dans une expression.

### 4.2 Les indices veulent un `i64`

- Il y a 1 036 `[... as i64]` dans `src/` et 1 184 dans les programmes ; `as i64` apparaît 2 815 fois dans les programmes.
- Certaines variables de boucle indexent pourtant directement (`tests/src/jobs.axle:121-122`), si bien que la règle ne se lit pas dans le code.

### 4.3 Pas de transtypage de bits

- **`src/render/cmd/cmd_codec.axle:9-12`.** Un `f32` est décomposé par divisions et multiplications par deux successives, faute de transtypage flottant vers bits. NaN et l'infini y sont perdus.
- **`src/data/model/ieee.axle:3-6`.** Même travail fait en arithmétique `f64`.
- **Les autres passent par un pointeur `unsafe`**, avec un réinterprétage via `ptr<f32>` :
  - `src/data/serial/nbt_reader.axle:426-433` ;
  - `src/data/serial/nbt_writer.axle:102-107`.
- **Les tests passent par une voie SIMD.** `tests/src/regress_support.axle:5-6` et `:37,83` utilisent `i32x8.reinterpret`, et dusk `app/measure.axle` fait de même.
- **Coût.** Trois techniques différentes pour la même chose, dont une perd NaN et l'infini.

### 4.4 Autres

- **Pas de littéral d'infini.** Il faut le fabriquer par débordement (`tests/src/math_vec.axle:99`).
- **Pas de `-2147483648` littéral** (`tests/src/rng.axle:9-10`).
- **Une constante globale doit être un littéral.** Pas d'expression de constantes, pas de struct constante. Conséquence : des copies de π écrites à la main, comme `examples/rendering/dusk/src/app/options.axle` (`CLI_TURN : f64 = 6.2832`), `window.axle` (`57.29578 as f32`) ou `0.017453292519943295` dans les options, alors que `PI` est importé ailleurs. On trouve 63 motifs `6.28|3.14|1.57` dans les programmes.
- **`i8` est signé.** `src/data/bytes.axle:4-5` masque le signe à chaque lecture.
- **Pas d'entier de 128 bits**, donc pas de `Pcg64` (`src/core/rng/pcg32.axle:9-11`).
- **Pas d'`atan2` de la libc exposé** : les tests le refont à la main (`tests/src/math_trig.axle:25-35`).
- **Les voies SIMD n'ont pas de conversion flottant vers entier.** On passe par le nombre magique, puis `reinterpret` (`lux_simd.axle:15-16`).
- **`popcount64` existe**, dans `std::core::bits`, avec un seul `popcnt`, mais rien dans ludax ne le signalait. Je ne l'ai trouvé qu'en lisant la bibliothèque standard.

---

## 5. Syntaxe et expressivité

- **Pas de surcharge d'opérateurs.** Tout passe par des méthodes : `a.plus(b).scale(k)`, et `a += b` s'écrit `a.addIn(b)` (`src/core/math/vec3.axle:4-7`). On compte 33 méthodes `…In` dans le moteur, et dans les programmes 108 `.plus(`, 146 `.scale(` et 395 littéraux `Vec3 { x:, y:, z: }`.
- **Pas de tuple ni de retour multiple.** Le code chaud doit écrire dans un tableau de l'appelant : `src/core/field/lux_noise.axle:40-47` (`luxNoise2(…, mut out : f32[], at : i64)`), parce qu'une struct rendue par appel n'est pas gardée en registres (F14). Ça contredit la règle « pas de paramètres de sortie » de `doc/guide/style.md`.
- **Pas de fermeture qui capture.** Les kernels sont des classes, et l'ordre d'un tas est passé comme donnée `i64` (`src/core/collections/heap.axle:3-4`, `src/core/jobs/kernel.axle:9-10`).
- **Une panique ne se rattrape pas, et une exception vérifiée imposerait `!` à toute boucle chaude** (`vec.axle:11-14`). Les erreurs de contrat sont donc des abandons, et l'appelant doit demander d'abord avec `has`, `isEmpty` ou `getOr`.
- **Une exception sert de test de présence.** `argAt` lève `IndexOutOfBoundsException` et chaque programme l'attrape pour lire un argument (`examples/rendering/dusk/src/app/options.axle:468-473`, lumen `:257`, 25 `catch e : IndexOutOfBoundsException`), alors que `argc()` suffirait.
- **Pas de tableau de taille fixe** (`T[N]`, mal compilé en 0.18.3, `src/core/math/mat4.axle:2-4`). D'où les 16 champs nommés de `Mat4`, les 5 champs `lv1..lv4, tmp` au lieu d'un tableau de niveaux, et `colourA/B`, `stateA/B`.
- **Un bras de `match` en position d'instruction** doit être un seul appel ou une seule affectation `void`. Pour plusieurs instructions, il faut une fonction auxiliaire : `LumenApp::escape`, `nextFps`, `screenshot` dans `examples/rendering/dusk/src/app/window.axle`, cette session.
- **`spawn` est un mot réservé partout.** Une variable de particules a dû s'appeler `birth` (`src/sim/particles/particles.axle`).
- **Les chaînes de méthodes se coupent à chaque point** (`axle fmt`), si bien que les longues expressions vectorielles prennent une ligne par appel.

---

## 6. Noms et modules

- **Les noms globaux sont communs à tout le paquet (E0003).** Deux fichiers ne peuvent pas déclarer le même `fn helper` ou la même `const LIMIT`.
  - Le moteur compte 377 fonctions et 1 846 constantes globales, toutes préfixées par famille : `VW` 67, `GLTF` 67, `HYDRO` 66, `VOX` 61, `FLUID` 61, `TERRAIN` 53, `JSON` 52, `SKY` 45…
  - Les tests le rappellent en commentaire dans au moins 6 fichiers (`tests/src/collections.axle:29`, `world_json.axle:20`, `math_support.axle:5`…).
  - Cette session a dû renommer `solidLight` en `blockSolidLight`, `FOG_MIN` en `WORKER_FOG_MIN` et `EXPOSURE_FOLLOW` en `POST_EXPOSURE_FOLLOW`.
  - **Coût.** Des noms longs à chaque appel, et un schéma de préfixes à apprendre.
- **Les couches ne sont pas imposées par le compilateur.** Les couches 1 à 7 de `CLAUDE.md`, et l'interdit que `src/voxel` et `src/openworld` s'importent, ne tiennent que par la relecture.
- **Le paquet de la bibliothèque n'épingle pas `opt-level = 3`** : le `axle.toml` racine n'a pas de `[profile]`. Chaque paquet qui en dépend doit penser à le faire.

---

## 7. Performance et code généré

| Limite | Preuve | Coût | Id |
|---|---|---|---|
| `--target-cpu native` n'est pas accessible depuis le fichier projet | `AXLE_COMPILER_FINDINGS.md:46-55` | −18 % mesurés | F1 |
| La contraction FMA est appliquée à 94,6 % des opérations flottantes | F2 | deux builds avec des `--target-cpu` différents peuvent différer en bits de poids faible : le déterminisme n'est garanti qu'à binaire égal | F2 |
| Un garde de piège sur chaque division flottante | handbook `standards/01-hot-loop-rules.md` §3 | 110 gardes dans la marche de rayons ; chaque division est protégée à la main dans le code | F3 |
| Deux contrôles de bornes par pas de DDA, qu'on pourrait prouver inutiles | F4 | 41 dans la marche de rayons, 24 dans `SkyGrid.look` ; tables agrandies pour rendre un indice `u8` prouvable | F4 |
| Des corps de panique dupliqués | F5 | 472 sites, une même chaîne référencée 238 fois | F5 |
| `-O 1` ne vectorise pas | F6, `CLAUDE.md` | 3 à 4 fois plus lent ; `opt-level = 3` à épingler par paquet | F6 |
| Le cœur trilinéaire n'est pas inliné | F7 | — | F7 |
| `Vec3` vectorisé en `<2 x float>`, la composante z restant seule | F8 | scalaires écrits à la main dans les boucles de post (`pathlight_post.axle`, `bright`) | F8 |
| `.fma()` passe par un trampoline de dispatch | F11, `lux_simd.axle:12-14` | 3,77 ns contre 0,41 ns par pixel ; règle tenue par un commentaire seulement | F11 |
| Une struct construite ou rendue à chaque tour n'est pas gardée en registres | F14, handbook `render/13-dusk.md:284-286` | −17 % sur la marche (188 → 220 ns) ; paramètres de sortie ; `canJump` avant `columnJump` | F14 |
| Un appel à `exp` scalaire, un `sqrt` ou du RVB entrelacé arrêtent la vectorisation | `lux_simd.axle:3-10`, handbook `standards/01-hot-loop-rules.md` §3 | Beer-Lambert à 14,0 ns contre 0,53 ns par pixel ; 810 ms contre 92 ms en C avec `sqrt` | — |
| Un champ relu après chaque écriture par un tableau (aliasing supposé) | handbook R4 | chaque boucle chaude lie ses champs à des variables locales avant la boucle (`pathlight_post`, `lux_upscale`, `lux_field`) : 13 ms par frame avant la règle | R4 |
| `--codegen-units 1` uniquement en ligne de commande | handbook `history/2026-11-optimisation.md:191` | −10 % d'inlining entre unités si on l'oublie | — |
| `new T[n]` zéro la mémoire (`calloc` dans l'IR), mais rien ne le documente | IR de `LumenFrame.fit` (`calloc`) | des boucles de remise à zéro redondantes juste après `new` (`FramePictures`, `FrameSet` pour `light`) | — |

---

## 8. Outillage

- **`axle fmt` réécrit `vendor/smalt`.** Il faut un script : `tools/fmt.sh`, qui énumère les dossiers. Le formateur s'arrête aussi sur `drop` dans les fichiers Wayland et réduit `src/render/glyphs.axle` à une fraction de sa taille (`tools/fmt.sh:1-12`). `tools/fmt.ps1` oublie `games/`.
- **Pas de découverte des tests.** Une suite `pub class …Suite` que personne n'appelle compile et ne tourne jamais. `tools/suites.sh` vérifie par grep (`tests/src/main.axle` l. 1-8).
- **Diagnostics par grep d'IR.** F10 se vérifie par `grep -c "rc.dec.* = add i32"`, et la fuite §862 par lecture de l'IR (présence de `huge_free`) ou par l'audit (§1.7).
- **Écart de version.** `CLAUDE.md` épingle `0.19.0-dev 93b6b5e` alors que le compilateur installé est `0.23.0`. Le code cite 0.18.3, 0.19, 0.20, 0.22 et 0.23.
- **Outils annoncés absents.** `tools/axle2glsl` est nommé dans `src/render/light/light_math.axle:4-5`, et un générateur de code « à la place de la réflexion » dans `doc/guide/architecture.md`, règle 3. Seuls `gen_math_f64.sh` et le générateur Python de blockland existent.

---

## 9. Citations de 0.18.3 à revérifier sur 0.23

Le code garde des contournements justifiés par des bugs de 0.18.3, sans que personne n'ait vérifié s'ils existent encore :

| Contournement | Où | Bug cité |
|---|---|---|
| `unsupported` pour `string` dans `Vec`, `Map`, `Ring`, `Slab` | `src/core/collections/vec.axle:8,29-41` | double libération à la croissance |
| Pas de `T[N]` | `src/core/math/mat4.axle:3`, `CLAUDE.md` | écritures mal compilées |
| Pas de `Handle<T>` | `src/core/id/entity_id.axle:5` | littéral de struct générique |
| Comptes non atomiques hors threads | `src/data/serial/name_table.axle:4-7`, `src/core/log/memory.axle:8` | compteurs non atomiques |
| Copie d'un handle sur un thread de cuisson | `src/voxel/light/trace.axle:22-26` | « strong count underflow » |
| Champs génériques à travers un cycle d'import | `games/bastion/src/sim/world.axle:5` | — |

Chacun mérite une repro dans `tools/axle_repro/`. Un contournement devenu inutile se retire, sinon il devient une règle de plus qu'on ne comprend plus.

---

## 10. Dette de ludax révélée au passage (pas du langage)

Ces points ne viennent pas d'Axle. On les a trouvés en cherchant :
- **Les mesures de qualité de dusk ne couvraient pas la vue fixe avec l'horloge qui tourne** (le cas du joueur immobile) : `--flicker` garde l'historique court, `--settle` s'arrête 40 frames après le mouvement. Ajoutés : `--flicker --steady`, `--shown WxH` (taille d'affichage non entière), `--dump PREFIX` (les frames à analyser), `--fixed-exposure`. Une régression de scintillement avait passé tous les tests pour cette raison.
- **dusk et lumen sont deux branches d'un même code.** Les mêmes fichiers et classes divergent : 548 lignes de `diff` sur `frame.axle`, 456 sur `options.axle`, 388 sur `scene.axle`, 385 sur `worker.axle`. Un correctif doit être fait deux fois, comme le décodage des lampes (B1) ou la fuite §862, que lumen ne copie pas puisqu'il recopie la sortie.
- **Six analyseurs de nombres maison**, un par fichier d'options : dusk `options.axle:632,648`, lumen `:406,422`, fluidview `:494,510`, terrain_preview `:133`, blockland `mc_options.axle:353,403`.
- **Constantes FNV-1a recopiées cinq fois** : dusk `app/measure.axle:70-71`, blockland `mc_state_models.axle:23-24` et `mc_chunk_nbt.axle:59-60`, `tests/src/regress_support.axle:14-15`, `tests/src/id.axle:36`.
- **Une copie périmée d'un sous-système.** `examples/water/fluidview/legacy_fall/` contient quatre fichiers (environ 1 000 lignes) qui doublent `src/water/fall_*`, sans être référencés.
- **Écarts de `CLAUDE.md`.** La fonction `fresh` de copie de chaîne n'existe pas, puisque l'idiome est `+ ""`. Et la bibliothèque elle-même n'épingle pas `opt-level = 3`.
- **`Shared<LumenEnv>` passé en paramètre** à chaque méthode de rayon du worker de dusk (`render/worker.axle`, 10 signatures). Ça coûte peut-être un retain/release par appel : **à vérifier** dans l'IR.

---

## 11. Ce qu'il faudrait au compilateur, par priorité

1. **§862 : au moins un avertissement.** Le compilateur sait déjà qu'un stockage fuit (`DisplacedValueShared`). Le dire, en nommant la sortie qui a disqualifié le champ, transformerait une fuite silencieuse de centaines de Mo en une ligne de diagnostic. Ensuite, n'écarter un champ que pour les sorties qui peuvent survivre au stockage.
2. **Champs de type trait qui tiennent une classe (E0709).** Un seul pool par programme deviendrait possible : on passerait de 73 threads à 23, et les kernels-répartiteurs disparaîtraient.
3. **F10 : suivre un trait jusqu'à ses implémenteurs** dans l'analyse `thread_locality`. C'est le seul bug qui corrompt la mémoire, et il ne tient aujourd'hui que par une fonction morte.
4. **Destructeurs de fin de portée pour les ressources**, ou au moins un lint « ouvert sans `defer` ».
5. **Littéraux flottants typés par le contexte**, comme en Rust, pour faire disparaître environ 3 700 casts.
6. **Indices entiers de toute largeur.**
7. **Registres pour les petites structs rendues ou construites par tour de boucle (F14)**, et `Vec3` vectorisé en entier (F8). Les paramètres de sortie et les scalaires écrits à la main disparaîtraient.
8. **`[profile] target-cpu` et `codegen-units`** dans le fichier projet (F1).
9. **Transtypage de bits `f32` ↔ `i32`**, et conversion d'un entier en `enum` contrôlée.
10. **Un audit de propriété qui donne le type et le nom du champ** et qui ignore les scalaires ; et un `--alloc-stats` qui donne le pic et la ventilation par site.
