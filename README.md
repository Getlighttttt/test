# OZ – Zhlukovanie a klasifikácia skupín v anonymizovaných údajoch

Semestrálne zadanie z predmetu OZ (úroveň 3). Projekt rieši dve nadväzujúce úlohy podľa metodológie CRISP-DM:

1. **Popisná úloha:** zhlukovaním (K-Means, GMM, štruktúrovaný hierarchický GMM) nájsť v neoznačených údajoch skryté skupiny, opísať ich a vytvoriť z nich cieľový atribút.
2. **Prediktívna úloha:** naučiť klasifikátory (rozhodovací strom, k-NN, gradient boosting, neurónová sieť), ktoré nové pozorovanie zaradia do jednej zo siedmich nájdených skupín, optimalizovať ich parametre a vyhodnotiť ich.

Všetky zdrojové kódy sú v `src/`, výsledky (tabuľky a grafy) v `results/` a uložené modely v `models/`.

**Obsah:** 1 Pochopenie problému a cieľa · 2 Metodológia · 3 Pochopenie údajov · 4 Príprava údajov · 5 Popisné modelovanie · 6 Vyhodnotenie popisného modelu · 7 Cieľový atribút a príprava dát pre klasifikáciu · 8 Prediktívne modelovanie · 9 Vyhodnotenie prediktívnych modelov · 10 Nasadenie · 11 Obmedzenia · 12 Záver · 13 Inštalácia a spustenie · 14 Štruktúra projektu

## 1. Pochopenie problému a cieľa

### 1.1 Pôvod údajov

Údaje pochádzajú zo súťaže Kaggle [Tabular Playground Series – Jul 2022](https://www.kaggle.com/competitions/tabular-playground-series-jul-2022/overview). Súbor obsahuje 98 000 pozorovaní a 29 anonymizovaných numerických atribútov `f_00`–`f_28` bez cieľového atribútu. Súťažnou úlohou bolo zhlukovanie: pozorovania pochádzajú z neznámeho počtu skrytých populácií a ich skutočné príslušnosti nie sú zverejnené. Údaje sú syntetické a atribúty nemajú známy vecný význam.

### 1.2 Vedecký a biznis cieľ

**Popisná časť.** Cieľom je identifikovať skryté štatistické populácie v neoznačených numerických údajoch, preskúmať vzťahy medzi atribútmi a porovnať vhodné metódy zhlukovania. Výsledkom je reprodukovateľný popis štruktúry údajov a model schopný priradiť nové pozorovanie do jednej z identifikovaných skupín. V praxi to zodpovedá napríklad segmentácii zákazníkov, keď segmenty nie sú vopred známe.

**Prediktívna časť.** Zo zhlukovania vznikne cieľový atribút `target` (7 skupín). Cieľom je **naučiť klasifikátor, ktorý nové pozorovanie rýchlo a spoľahlivo priradí do jednej zo 7 skupín**. Praktická motivácia:

- **Nasadenie bez prepočítavania zhlukovania.** EM algoritmus sa pri nových dátach musí znova učiť. Klasifikátor sa naučí raz a potom už iba predikuje.
- **Vysvetliteľnosť.** Napríklad rozhodovací strom popíše hranice skupín pravidlami nad pôvodnými atribútmi.
- **Overenie, či sú skupiny „naučiteľné“.** Ak klasifikátor z pôvodných atribútov vie skupinu spoľahlivo zrekonštruovať, skupiny sú v priestore atribútov dobre definované. Ak nevie, ich hranice sú zložité alebo sa skupiny prekrývajú.

Naučenie klasifikátora na pseudooznačeniach zo zmesového modelu bol v súťaži bežný postup (zhluky z GMM → klasifikátor → spresnenie označení).

### 1.3 KDD ciele, vstupné atribúty a predikovaná hodnota

| | Popisná úloha | Prediktívna úloha |
|---|---|---|
| Typ úlohy | zhlukovanie (učenie bez učiteľa) | klasifikácia do 7 tried (učenie s učiteľom) |
| Vstupné atribúty | 29 atribútov; po analýze 14 relevantných (B + D) | 14 atribútov množiny P02: celočíselné `f_07`–`f_13` (skupina B) a spojité `f_22`–`f_28` (skupina D) |
| Výstup | príslušnosť ku skupine a posteriórne pravdepodobnosti | predikovaná hodnota `target` ∈ {0, …, 6} a pravdepodobnosti tried |
| Metódy | K-Means, GMM, štruktúrovaný hierarchický GMM (H03) | rozhodovací strom, k-NN, gradient boosting (HGB), neurónová sieť (MLP); referencie: majoritný klasifikátor, logistická regresia, QDA |

Pri klasifikácii sú z prediktorov vylúčené `id`, `target` a diagnostické pravdepodobnosti zhlukovacieho modelu.

**Dôležité obmedzenie:** `target` nie je pozorovaná skutočnosť, ale výstup fixného zhlukovacieho modelu H03 (v texte ho nazývame aj *učiteľ*). Presnosť klasifikátora preto meria **zhodu s učiteľom**, nie správnosť voči neznámym skutočným triedam. Označenia sú deterministickou funkciou atribútov B+D, takže teoretický strop presnosti je 100 %. Chyby klasifikátora vyjadrujú, nakoľko daná metóda dokáže aproximovať zložité (kvadratické, zmesové) hranice učiteľa.

### 1.4 Kritériá úspešnosti a merateľné ukazovatele

**Popisné modely** hodnotíme pomocou geometrických metrík, vierohodnosti pravdepodobnostného modelu, stability zhlukov, interpretovateľnosti ich profilov a výpočtovej náročnosti (definície v kap. 6).

**Prediktívne modely** hodnotíme na trénovacej aj testovacej množine týmito štatistikami:

| Štatistika | Význam pri 7 triedach |
|---|---|
| Presnosť (accuracy) | podiel správne zaradených pozorovaní |
| Kontingenčná tabuľka | počty skutočná × predikovaná trieda (7 × 7) |
| Senzitivita (recall, TPR) | pre triedu *c*: TP / (TP + FN), metóda jedna-proti-ostatným; uvádzame aj makro priemer |
| Špecifickosť (TNR) | pre triedu *c*: TN / (TN + FP); makro priemer |
| Presnosť predikcie (precision), F1 | doplnkové metriky po triedach |
| ROC krivka, AUC | jedna-proti-ostatným pre každú triedu, makro priemer AUC |
| Cohenova kappa, log-loss | zhoda očistená od náhody; kvalita pravdepodobností |

**Ekonomické ukazovatele.** Atribúty sú anonymizované, preto skutočné náklady v € nepoznáme. Technicky merateľné sú počet potrebných atribútov, čas výpočtu, kvalita a stabilita modelu. Prepočet štatistík na peniaze ukážeme na **hypotetickom scenári** (kap. 9). Klasifikátor zaraďuje nové záznamy (napr. zákazníkov) do 7 segmentov a každé nesprávne zaradenie stojí *c* € (napr. nevhodná ponuka). Očakávané náklady na *N* záznamov sú potom

  náklady = N × (1 − presnosť) × c.

Ak sú náklady rôznych zámen rôzne, náklady = Σᵢⱼ CMᵢⱼ × Cᵢⱼ, kde CM je kontingenčná tabuľka a C matica nákladov. Pri porovnaní dvoch modelov je úspora = (chyby₁ − chyby₂) × c. V tabuľkách preto uvádzame aj **počet chýb na 10 000 záznamov**.

### 1.5 Zdroje

Vstupný CSV súbor, Python a knižnice uvedené v `requirements.txt` (najmä scikit-learn, pandas, matplotlib), lokálne výpočtové prostredie a paralelné spracovanie nezávislých experimentov na CPU. Pri štruktúrovanom modeli boli využité publikované poznatky Yuriho Matiouna o pevnej štruktúre komponentov; ich pôvod je zaznamenaný v module `src/hierarchical_em.py`. Vlastná práca zahŕňa analýzu údajov, porovnanie všeobecných modelov, experimentálne overenie štruktúry, adaptáciu algoritmu, regularizáciu, soft EM, hodnotenie na oddelených množinách a celú prediktívnu časť.

## 2. Metodológia CRISP-DM

| Fáza | Popisná časť | Prediktívna časť | Kapitola |
|---|---|---|---|
| Pochopenie problému | vedecký a KDD cieľ, vstupy, kritériá hodnotenia | biznis motivácia, vstupy a cieľ, štatistiky a ich prepočet na € | 1 |
| Pochopenie údajov | kontrola kvality, štatistiky, distribúcie, korelácie, rozšírená analýza štruktúry | rozloženie tried, dôležitosť atribútov voči cieľu, vzťahy atribútov | 3, 7 |
| Príprava údajov | výber atribútov, transformácie, odvodené atribúty, PCA, rozdelenie údajov | výber množiny prediktorov, transformácia a štandardizácia podľa algoritmu | 4, 7, 8 |
| Modelovanie | K-Means, GMM a štruktúrovaný hierarchický GMM; výber a optimalizácia konfigurácií | 4 klasifikačné metódy + 3 referencie, optimalizácia parametrov krížovou validáciou | 5, 8 |
| Vyhodnotenie | metriky, stabilita, vizualizácie, profily a interpretácia | presnosť, kontingenčné tabuľky, senzitivita, špecifickosť, ROC/AUC na train aj test | 6, 9 |
| Nasadenie | uložené modely, export označených údajov | uložené klasifikátory, ukážka použitia | 10 |

Postup bol iteratívny. Po vyhodnotení pôvodných dvojzhlukových modelov sme sa vrátili k pochopeniu údajov, preskúmali ich vnútornú štruktúru a upravili modelovanie. Výsledok popisnej časti (cieľový atribút) je vstupom prediktívnej časti. Aj v nej sme sa vracali k predchádzajúcim fázam: výber atribútov sme overili modelmi a ladenie parametrov sme po prvom behu rozšírili (kap. 8).

## 3. Pochopenie údajov

Vstup: `data/raw/data.csv`, 98 000 pozorovaní, 30 stĺpcov (identifikátor `id` a 29 numerických atribútov `f_00` až `f_28`). Pôvodný cieľový atribút neexistuje. Keďže ide o jediný súbor, spájanie vstupných dátových súborov nebolo potrebné.

| Skupina | Atribúty | Počet | Charakteristika |
|---|---|---:|---|
| A | `f_00`–`f_06` | 7 | Spojité, približne štandardne normálne; kandidáti na šum. |
| B | `f_07`–`f_13` | 7 | Nezáporné celočíselné hodnoty, prevažne pravostranná šikmosť. |
| C | `f_14`–`f_21` | 8 | Spojité, približne štandardne normálne; kandidáti na šum. |
| D | `f_22`–`f_28` | 7 | Spojité hodnoty s komplexnejšou štatistickou štruktúrou. |

Skript `data_analysis.py` kontroluje chýbajúce, duplicitné a nekonečné hodnoty, počty unikátnych hodnôt, priemery, smerodajné odchýlky, kvartily, rozptyl, šikmosť a exces špicatosti. V údajoch neboli zistené chýbajúce hodnoty; nebolo potrebné imputovať. Potenciálne extrémy boli identifikované pravidlom 1,5 × IQR. Neboli odstránené, pretože môžu predstavovať legitímne časti distribúcie. Všetkých 98 000 pozorovaní bolo zachovaných.

Pearsonova korelácia hodnotí lineárne vzťahy, Spearmanova monotónne vzťahy. Neboli identifikované dvojice s absolútnou Pearsonovou koreláciou aspoň 0,8. Slabá globálna korelácia však nevylučuje vzťahy v jednotlivých populáciách. Neskôr sme preto skúmali aj korelácie podmienené príslušnosťou k skupine.

![Distribúcie atribútov](results/figures/feature_distributions.png)

![Pearsonova korelačná matica](results/figures/correlation_pearson.png)

Podrobné tabuľky sú v `results/tables/`: `descriptive_statistics.csv`, `outlier_summary.csv`, `pearson_correlation.csv` a `spearman_correlation.csv`.

## 4. Príprava údajov pre zhlukovanie

### 4.1 Rozdelenie množín

Rozdelenie je reprodukovateľné pomocou `random_state=42` a náhodného premiešania. Identifikátor nie je vstupom modelov.

| Množina | Počet | Podiel z celku |
|---|---:|---:|
| Fitting – učenie počas výberu modelov | 62 720 | 64 % |
| Validačná | 15 680 | 16 % |
| Testovacia | 19 600 | 20 % |
| Finálna trénovacia (fitting + validácia) | 78 400 | 80 % |

Pri modelovaní sa parametre škálovania a PCA odhadujú len z príslušnej učiacej množiny. Prvotný EDA sa uskutočnil na celom súbore; testovacia množina bola tiež vyhodnotená pri pôvodných binárnych modeloch. Nie je teda úplne nepreskúmanou množinou v rámci celého projektu. Pri ďalšom výbere hierarchických konfigurácií sa nepoužívala na učenie ani ladenie.

### 4.2 Experimentálne reprezentácie

| Verzia | Atribúty | Predspracovanie | Rozmer |
|---|---|---|---:|
| V01 | A+B+C+D | Bez úprav | 29 |
| V02 | A+B+C+D | StandardScaler | 29 |
| V03 | A+B+C+D | RobustScaler | 29 |
| V04 | A+B+C+D | log1p skupiny B, StandardScaler | 29 |
| V05 | B+D | Bez škálovania | 14 |
| V06 | B+D | StandardScaler | 14 |
| V07 | B+D | RobustScaler | 14 |
| V08 | B+D | log1p skupiny B, StandardScaler | 14 |
| V09 | B | StandardScaler | 7 |
| V10 | D | StandardScaler | 7 |
| V11 | A+C | StandardScaler, kontrolná množina | 15 |
| V12 | B+D | Päť odvodených atribútov, StandardScaler | 19 |
| V13 | B+D | StandardScaler, PCA (95 % rozptylu) | 13 |
| V14 | A+B+C+D | StandardScaler, PCA (95 % rozptylu) | 27 |
| V15 | B | Bez škálovania | 7 |
| V16 | D | Bez škálovania | 7 |

Odvodené atribúty: súčet, výberová smerodajná odchýlka a rozpätie hodnôt skupiny B; priemer a výberová smerodajná odchýlka skupiny D. StandardScaler centruje a škáluje atribúty smerodajnou odchýlkou, RobustScaler využíva medián a medzikvartilové rozpätie. PCA vytvára lineárne komponenty s maximálnym zachovaním rozptylu; v tomto prípade nepriniesla výraznú redukciu rozmeru (V13: 97,54 % zachovaného rozptylu; V14: 96,53 %).

Rozšírená analýza následne pridala mocninovú transformáciu skupiny B: `((1 + x)**0.47 - 1) / 0.47`. Tá znižuje šikmosť bez zmeny poradia hodnôt. Skupina D sa vo finálnom hierarchickom modeli používa bez škálovania, aby sa zachovala interpretácia jej stredných hodnôt a rozptylov.

## 5. Popisné modelovanie

### 5.1 K-Means

K-Means minimalizuje súčet štvorcov euklidovských vzdialeností pozorovaní od centroidov. Strieda priradenie k najbližšiemu centroidu a výpočet nových centroidov ako priemerov zhlukov. Je vhodný najmä pre kompaktné zhluky, ale má obmedzenia pri prekrývajúcich sa populáciách s rozdielnymi kovarianciami.

Prvotný screening: 16 reprezentácií × 14 hodnôt `k` (2–15) = 224 konfigurácií; 20 000 učiacich a 3 000 validačných pozorovaní, `n_init=5`, `max_iter=300`, inicializácia k-means++, seed 42. Najlepšia geometrická separácia bola dosiahnutá pre V15 a dva zhluky (silhouette približne 0,2222).

![K-Means – porovnanie konfigurácií](results/figures/kmeans_silhouette_heatmap.png)

### 5.2 Gaussian Mixture Model (GMM)

GMM modeluje hustotu ako váženú zmes normálnych rozdelení. Každý komponent má vektor stredných hodnôt, kovariančnú maticu a váhu. Kovariancia opisuje rozptyly a lineárne vzťahy medzi atribútmi; model umožňuje prekrývanie komponentov a pravdepodobnostné priradenie.

Algoritmus EM (Expectation-Maximization) strieda E-krok, v ktorom sa počítajú posteriorné pravdepodobnosti komponentov, a M-krok, v ktorom sa podľa nich aktualizujú parametre zmesi.

| Typ kovariancie | Význam |
|---|---|
| `spherical` | Jeden rozptyl pre všetky rozmery daného komponentu. |
| `diag` | Samostatné rozptyly, nulové mimodiagonálne kovariancie. |
| `tied` | Jedna spoločná plná kovariančná matica. |
| `full` | Vlastná plná kovariančná matica každého komponentu. |

Screening: V01, V05, V06, V09, V10, V11, V15 a V16; 1–20 komponentov; štyri typy kovariancie; 640 konfigurácií, `n_init=2`, `max_iter=200`, `reg_covar=1e-6`, `tol=1e-3`. Použité boli rovnaké veľkosti vzoriek ako pri K-Means. Jednokomponentové modely slúžili ako štatistická referencia, nie ako viac-zhlukové riešenia.

Najlepší silhouette dosiahol V15 s dvoma komponentmi a `tied` kovarianciou (približne 0,2746). BIC pri viacerých reprezentáciách preferoval podstatne vyššie počty komponentov. Pre V11 (A+C) preferoval jediný komponent, čo podporuje hypotézu šumu.

![GMM – BIC](results/figures/gmm_bic_curves.png)

### 5.3 Optimalizácia a stabilita pôvodných modelov

Po screeningu sme vybrali 14 konfigurácií K-Means a 24 konfigurácií GMM. Každá bola trénovaná s piatimi seedmi (42, 123, 456, 789, 2026), spolu 190 behov. Učenie využívalo 62 720 pozorovaní, predikcia 15 680 validačných pozorovaní; geometrické metriky boli počítané na pevnej vzorke 3 000. K-Means používal 10 inicializácií, GMM 3 inicializácie a najviac 500 iterácií. Pri vybraných GMM sa počet komponentov rozšíril až na 30.

Nasledovalo 48 behov ôsmich kandidátov: jeden plný fitting a päť náhodných 80 % podvzoriek fitting množiny (50 176 pozorovaní). Predikcie na rovnakej validačnej množine boli porovnávané pomocou Adjusted Rand Index (ARI), ktorý je invariantný voči prečíslovaniu zhlukov.

| Model | Validačný silhouette | Priemerný ARI medzi podvzorkami | Minimálny ARI |
|---|---:|---:|---:|
| K-Means V15, k=2 | 0,222443 | 0,992414 | 0,983687 |
| K-Means V05, k=2 | 0,201263 | 0,993883 | 0,988937 |
| K-Means V09, k=5 | 0,161205 | 0,983681 | 0,975400 |
| GMM V15, tied, k=2 | 0,276954 | 0,991426 | 0,983572 |
| GMM V05, tied, k=2 | 0,253826 | 0,990818 | 0,980891 |
| GMM V09, tied, k=2 | 0,210099 | 0,987552 | 0,973719 |
| GMM V15, tied, k=6 | 0,150953 | 0,966655 | 0,957397 |
| GMM V09, tied, k=6 | 0,153833 | 0,739810 | 0,397946 |

![Stabilita a separácia](results/refinement/refinement_stability.png)

Oba vybrané binárne modely V15 boli následne natrénované na všetkých 78 400 trénovacích pozorovaniach. K-Means mal celkové rozdelenie 70 301 / 27 699; GMM 86 322 / 11 678. Testovací silhouette bol 0,211830 pre K-Means a 0,265020 pre GMM. Binárny GMM rozlišoval najmä pozorovania s vysokými hodnotami `f_09`. Tieto modely ostávajú referenčnými riešeniami.

### 5.4 Rozšírená analýza štruktúry

Geometrická stabilita dvojzhlukového riešenia neznamená obnovu všetkých populácií. Na základe publikovanej hypotézy o štruktúre údajov sme preto overili 12 konfigurácií plného GMM s tromi seedmi (36 behov):

- B: pôvodné hodnoty, log1p a mocninová transformácia; 2 a 7 komponentov.
- D: pôvodné hodnoty; 7, 35, 42 a 49 komponentov.
- B+D: mocninová transformácia B, pôvodná D; 7 a 42 komponentov.

Priemerná absolútna šikmosť B poklesla z približne 0,766 na 0,139 po mocninovej transformácii. Transformácia je vhodnejšia pre aproximáciu normálnym rozdelením, hoci údaje zostávajú diskrétne.

![Porovnanie transformácií](results/advanced_analysis/B_transformations.png)

| Komponenty GMM na D | BIC | Validačná log-vierohodnosť |
|---:|---:|---:|
| 7 | 1 568 793 | −12,5245 |
| 35 | 1 500 276 | −11,9269 |
| 42 | 1 492 454 | −11,8408 |
| 49 | 1 490 192 | −11,8047 |

Voľne učený 42-komponentový GMM odhalil všetkých sedem očakávaných dvojíc šumových atribútov, ale aj jednu dodatočnú dvojicu. Počty komponentov pri očakávaných dvojiciach boli 6, 7, 6, 5, 6, 5, 6; dodatočná dvojica mala jeden komponent. Štruktúra sa teda približne reprodukovala, nie presne. Mediány a odchýlky naučených stredných hodnôt od šablón podporujú hypotézu hodnôt −1, 0 a +1. Samotné BIC nepotvrdzuje optimum 42, keďže 49-komponentový model dosiahol lepšiu hodnotu.

![Naučené stredné hodnoty komponentov](results/advanced_analysis/D_component_means.png)

Korelácie B–D v odvodených skupinách boli prevažne slabé. To podporuje blokovú kovariančnú aproximáciu, ale nepreukazuje štatistickú nezávislosť.

### 5.5 Štruktúrovaný hierarchický GMM

Finálny model používa 14 atribútov: transformovaných sedem celočíselných B a sedem pôvodných spojitých D. Model má sedem nadradených skupín, každá so šiestimi Gaussian komponentmi. Celkový počet komponentov je 42.

```mermaid
flowchart TD
    A[14 atribútov B + D] --> B[42 Gaussian komponentov]
    B --> C[7 skupín po 6 komponentov]
    C --> D[Súčet posteriorných pravdepodobností v skupine]
    D --> E[target 0 až 6]
```

Šesť komponentov jednej skupiny má spoločný vektor priemerov a kovariančnú maticu B. V D majú spoločnú dvojicu štandardne normálnych šumových atribútov (priemer 0, rozptyl 1), zatiaľ čo zvyšných päť atribútov má pevné priemery −1 alebo +1 a kovariancie špecifické pre komponent. Preto je možné komponenty modelovať ako podzhluky jednej nadradenej populácie. Nejde o aglomeratívne hierarchické zhlukovanie ani o následné zlučovanie podľa euklidovskej vzdialenosti.

| Skupina | Dvojica šumových atribútov v D |
|---:|---|
| 0 | f_22, f_23 |
| 1 | f_25, f_26 |
| 2 | f_22, f_27 |
| 3 | f_23, f_27 |
| 4 | f_24, f_27 |
| 5 | f_26, f_27 |
| 6 | f_26, f_28 |

Kovariančná matica každého komponentu má po príslušnom usporiadaní atribútov bloky 7×7 (B), 5×5 (aktívne D) a jednotkový blok 2×2 (šumové D). Krížové bloky sú nulové. Pevné priemery a dvojice šumu sú prevzaté štrukturálne predpoklady, nie voľne naučené parametre. Váhy všetkých 42 komponentov sú fixované na 1/42. Model sa učí sedem vektorov priemerov B, sedem kovariančných matíc B a 42 kovariančných matíc aktívnej D.

![Príklad kovariančnej matice](results/final_hierarchical/covariance_group_0.png)

EM pracuje v logaritmickom priestore s Choleského rozkladom a `logsumexp`, aby sa obmedzilo numerické podtečenie. Hard EM používa jedno najpravdepodobnejšie priradenie; soft EM používa vážené príspevky všetkých komponentov. Regularizácia H02/H03 obmedzuje vlastné čísla kovariančných matíc zdola hodnotou `1e-5`.

| Konfigurácia | Aktualizácia | Regularizácia | Ukončenie |
|---|---|---|---|
| H01 | Hard EM, nulovanie malých kovariancií B | Nie | 20 iterácií |
| H02 | Hard EM, nulovanie malých kovariancií B | Áno | Stabilné priradenia, najviac 100 iterácií |
| H03 | Soft EM | Áno | Zmena log-vierohodnosti pod 1e-6, najviac 100 iterácií |

Pre každý variant sa vykonal plný fitting a päť 80 % podvzoriek (18 behov). Inicializácia je deterministická na základe šablón, preto sa skúmala stabilita pri zmene učiacej vzorky.

| Metrika (plný fitting, validácia) | H01 | H02 | H03 |
|---|---:|---:|---:|
| Log-vierohodnosť | −23,039867 | −23,040149 | **−23,026784** |
| Silhouette | 0,027326 | 0,027326 | 0,027501 |
| Priemerný ARI skupín | 0,987333 | 0,987035 | 0,987107 |
| Minimálny ARI skupín | 0,985283 | 0,985272 | 0,986337 |
| Priemerný ARI komponentov | 0,978294 | 0,978069 | 0,977942 |

![Priebeh učenia EM](results/hierarchical_em/convergence.png)

H03 bol vybraný spomedzi štruktúrovaných variantov pre lepšiu validačnú log-vierohodnosť a vysokú stabilitu. Neznamená to, že má najvyššiu vierohodnosť zo všetkých bežných GMM: neobmedzený 42-komponentový B+D model dosiahol −22,0921. H03 uprednostňuje interpretovateľnú sedemskupinovú štruktúru a zdieľanie parametrov pred úplne voľným fitovaním hustoty.

## 6. Vyhodnotenie popisného modelu

### 6.1 Metriky

- Silhouette: pomer vnútrozhlukových a medzizhlukových vzdialeností; vyššia hodnota je priaznivejšia.
- Davies-Bouldin: podobnosť zhlukov vzhľadom na ich rozptyl a vzdialenosť; nižšia hodnota je priaznivejšia.
- Calinski-Harabasz: pomer medzizhlukového a vnútrozhlukového rozptylu; vyššia hodnota je priaznivejšia.
- BIC/AIC: penalizovaná vierohodnosť; nižšie hodnoty sú priaznivejšie pri rovnakej reprezentácii údajov.
- Log-vierohodnosť: priemerný logaritmus hustoty pozorovaní; vyššia hodnota vyjadruje lepší štatistický fit v rovnakom priestore.
- ARI: zhoda dvoch rozdelení po korekcii náhodnej zhody; 1 znamená identické rozdelenia.
- Posteriorná istota: maximálna modelová pravdepodobnosť priradenia; nie je to meraná presnosť voči skutočným triedam.

H03 bol finálne natrénovaný na 78 400 pozorovaniach a konvergoval po 20 iteráciách. Skupinový cieľ sa určuje súčtom posteriorných pravdepodobností všetkých šiestich komponentov danej skupiny. To sa môže líšiť od priradenia nadradenej skupiny jediného najpravdepodobnejšieho komponentu.

| Metrika | Trénovacia | Testovacia |
|---|---:|---:|
| Počet pozorovaní | 78 400 | 19 600 |
| Obsadené skupiny / komponenty | 7 / 42 | 7 / 42 |
| Priemerná log-vierohodnosť | −22,950339 | −22,933141 |
| Priemerná skupinová istota | 92,78 % | 92,75 % |
| Skupinová istota aspoň 90 % | 78,48 % | 78,52 % |
| Priemerná komponentová istota | 85,42 % | 85,45 % |
| Silhouette (transformovaný priestor) | 0,030614 | 0,028151 |
| Davies-Bouldin | 3,942714 | 3,953751 |
| Calinski-Harabasz | 114,649491 | 114,052152 |
| Silhouette (štandardizovaný transformovaný priestor) | 0,029911 | 0,027297 |

Geometrické metriky sú počítané na deterministických vzorkách 3 000 pozorovaní. Nízky silhouette znamená slabú geometrickú separáciu, nie automaticky nekvalitnú obnovu prekrývajúcich sa štatistických populácií. Hodnoty z rôznych atribútových priestorov nemožno priamo porovnávať bez zohľadnenia reprezentácie.

### 6.2 Rozdelenie skupín

| Skupina | Train | Test | Celkom | Podiel |
|---:|---:|---:|---:|---:|
| 0 | 8 998 | 2 282 | 11 280 | 11,51 % |
| 1 | 11 296 | 2 805 | 14 101 | 14,39 % |
| 2 | 13 118 | 3 268 | 16 386 | 16,72 % |
| 3 | 11 740 | 2 908 | 14 648 | 14,95 % |
| 4 | 10 612 | 2 573 | 13 185 | 13,45 % |
| 5 | 9 879 | 2 523 | 12 402 | 12,66 % |
| 6 | 12 757 | 3 241 | 15 998 | 16,32 % |
| **Spolu** | **78 400** | **19 600** | **98 000** | **100 %** |

![Rozdelenie skupín](results/final_hierarchical/group_sizes.png)

![PCA siedmich skupín](results/final_hierarchical/group_pca.png)

![PCA 42 podzhlukov](results/final_hierarchical/component_pca.png)

PCA je použitá na vizualizáciu, nie na učenie H03. Dvojrozmerná projekcia nezachováva všetky vzťahy štrnásťrozmerného priestoru.

### 6.3 Interpretácia atribútov a profilov

Eta squared (η²) je podiel medziskupinového súčtu štvorcov na celkovom súčte štvorcov atribútu. Vyjadruje asociáciu rozdielov v priemeroch atribútu s odvodeným cieľom, nie kauzalitu ani nezávislú prediktívnu dôležitosť.

| Atribút | η² na trénovacej množine |
|---|---:|
| f_09 | 0,5758 |
| f_12 | 0,3749 |
| f_08 | 0,3055 |
| f_07 | 0,2971 |
| f_10 | 0,2482 |
| f_11 | 0,2331 |
| f_13 | 0,1626 |
| f_25 | 0,0711 |
| f_23 | 0,0650 |

Všetky atribúty A a C majú na trénovacej množine η² pod 0,0002. Výsledky podporujú ich vylúčenie, ale nepreukazujú neprítomnosť všetkých možných vzťahov. Skupina B výrazne rozlišuje priemery skupín, zatiaľ čo význam D sa prejavuje aj prostredníctvom kovariancií a podzhlukov. Kompletné hodnoty všetkých 29 atribútov sú v `feature_association.csv`.

![Profily skupín](results/final_hierarchical/group_profiles.png)

![Asociácie atribútov](results/final_hierarchical/feature_association.png)

![Istota priradenia](results/final_hierarchical/confidence.png)

Pôvodné binárne rozdelenie GMM zachytávalo predovšetkým časť skupiny 4 a skupiny 3. ARI medzi binárnym GMM a H03 je na testovacej množine 0,0400; pri K-Means a H03 je 0,1176. Ide o rozdielne rozdelenia, nie o dôkaz chyby jedného modelu voči známym triedam.

### 6.4 Súhrn vykonaných experimentov

| Etapa | Behy |
|---|---:|
| K-Means screening | 224 |
| GMM screening | 640 |
| Refinement | 190 |
| Vyhodnotenie kandidátov a podvzoriek | 48 |
| Finálne binárne modely | 2 |
| Rozšírená analýza | 36 |
| Hierarchické EM experimenty | 18 |
| Finálny H03 | 1 |
| **Spolu** | **1 159** |

Počet označuje experimentálne behy, nie jednotlivé interné inicializácie alebo pomocné transformácie.

## 7. Cieľový atribút a príprava dát pre klasifikáciu

### 7.1 Vstupné súbory a cieľový atribút

Finálne súbory sú v `data/processed/hierarchical/`:

| Súbor | Obsah |
|---|---|
| `train_labeled.csv` | 78 400 riadkov, 31 stĺpcov |
| `test_labeled.csv` | 19 600 riadkov, 31 stĺpcov |
| `label_metadata.json` | Definícia cieľa, rozdelenie, množiny prediktorov a hash vstupných údajov |

Každý CSV obsahuje `id`, všetkých 29 pôvodných atribútov a `target` (0–6). Pôvodné hodnoty zostávajú zachované. Nevykonáva sa filtrovanie podľa istoty. Identifikátor, cieľ ani diagnostické pravdepodobnosti nesmú byť vstupnými prediktormi.

| Množina | Prediktory | Účel |
|---|---|---|
| P01 | Všetkých 29 | Úplná referencia |
| P02 | B+D (14) | Relevantné atribúty finálneho modelu |
| P03 | B (7) | Predikcia len z celočíselných atribútov |
| P04 | B bez f_09 (6) | Ablačný experiment, nie vopred potvrdené optimum |
| P05 | D (7) | Predikcia len zo spojitých atribútov |
| P06 | A+C (15) | Kontrolná množina šumových atribútov |

Binárne označenia v `data/processed/` sú zachované iba ako referencia; na klasifikáciu sa používajú súbory z podpriečinka `hierarchical/`. Klasifikátory používajú rovnaké rozdelenie train/test ako zhlukovanie (80/20, `random_state=42`), takže testovacie dáta nevideli pri učení ani učiteľ, ani klasifikátor. Modely a hyperparametre sme vyberali iba na trénovacej množine stratifikovanou krížovou validáciou a testovaciu množinu sme použili iba na finálne vyhodnotenie. Pri krížovej validácii klasifikátora sa učiteľ znovu neučí v jednotlivých foldoch, takže nejde o nezávislé hodnotenie celého reťazca zhlukovania a klasifikácie.

### 7.2 Chýbajúce a extrémne hodnoty

Chýbajúce hodnoty sa v dátach nenachádzajú (kontrolované pri načítaní). Extrémy podľa pravidla 1,5 × IQR sme podobne ako v popisnej časti **neodstraňovali**, pretože sú súčasťou rozdelení (napr. pravostranne zošikmené počty v B) a odstránením by sa zmenila populácia, na ktorej sa hodnotí. Vplyv extrémov na metódy citlivé na mierku (k-NN, MLP, logistická regresia, QDA) zmierňuje mocninová transformácia B a štandardizácia (kap. 8).

### 7.3 Rozloženie cieľového atribútu

Triedy sú približne vyvážené (11,5 % – 16,7 %), preto nebolo potrebné prevzorkovanie ani váhy tried. Pri delení na foldy používame stratifikáciu.

| Trieda | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train | 8 998 | 11 296 | 13 118 | 11 740 | 10 612 | 9 879 | 12 757 |
| Test | 2 282 | 2 805 | 3 268 | 2 908 | 2 573 | 2 523 | 3 241 |

Majoritný klasifikátor (vždy trieda 2) dosahuje presnosť iba ≈ 16,7 %. To je referenčná dolná hranica.

### 7.4 Kvantitatívna dôležitosť atribútov voči cieľu

Na trénovacej množine sme pre všetkých 29 atribútov vypočítali **vzájomnú informáciu** (mutual information, MI) s cieľom a **ANOVA F-test** (rozdiel priemerov atribútu medzi triedami). Skript: `classification_experiments.py`, výstup `results/classification/tuning/attribute_relevance.csv`.

| Atribút | Skupina | MI [nat] | ANOVA F | p-hodnota |
|---|---|---:|---:|---:|
| f_09 | B | 0,401 | 17 736 | < 0,001 |
| f_12 | B | 0,259 | 7 836 | < 0,001 |
| f_08 | B | 0,226 | 5 747 | < 0,001 |
| f_10 | B | 0,197 | 4 312 | < 0,001 |
| f_07 | B | 0,195 | 5 522 | < 0,001 |
| f_11 | B | 0,143 | 3 972 | < 0,001 |
| f_13 | B | 0,108 | 2 537 | < 0,001 |
| f_26 | D | 0,086 | 765 | < 0,001 |
| f_27 | D | 0,083 | 767 | < 0,001 |
| f_23 | D | 0,077 | 908 | < 0,001 |
| f_25 | D | 0,070 | 1 000 | < 0,001 |
| f_22 | D | 0,065 | 460 | < 0,001 |
| f_28 | D | 0,038 | 143 | < 0,001 |
| f_24 | D | 0,029 | 152 | < 0,001 |
| A, C (15 atribútov) | A/C | ≤ 0,006 | ≤ 2,6 | väčšinou > 0,05 |

![Vzájomná informácia atribútov](results/classification/tuning/attribute_relevance.png)

Všetky atribúty B a D sú s cieľom štatisticky významne spojené. Atribúty A a C majú MI prakticky nulovú a ANOVA rozdiel nepotvrdzuje (jediná výnimka f_06, p = 0,017, je pri 15 testoch očakávaný náhodný výsledok). Atribúty D majú nižšiu MI ako B, hoci sú pre model dôležité. Skupiny sa v D líšia najmä **kovarianciou a polohou podzhlukov** (−1/+1), nie samotným priemerom. To jednorozmerné miery nezachytia.

### 7.5 Vzťahy medzi atribútmi

Najsilnejšie Spearmanove korelácie sú iba stredne silné a všetky sú vnútri skupiny B: f_08–f_09 (−0,34), f_09–f_12 (−0,33), f_10–f_13 (−0,30), f_10–f_11 (−0,26), f_12–f_13 (+0,24). Žiadny atribút sa nedá odvodiť z iných (|ρ| < 0,35), preto sme z dôvodu redundancie nevylúčili žiadny. Ako ukázala popisná časť, vzťahy medzi B a D sa prejavujú až podmienene v rámci skupín, cez kovariančné matice komponentov.

### 7.6 Výber množiny prediktorov

Množiny P01–P06 pripravené v popisnej časti sme porovnali troma metódami s predvolenými parametrami a 5-fold stratifikovanou CV na trénovacej množine (`predictor_set_screening.csv`):

| Množina | Atribúty | Strom (hĺbka 10) | QDA | HGB |
|---|---|---:|---:|---:|
| P01 | všetkých 29 | 0,695 | 0,841 | 0,872 |
| **P02** | **B + D (14)** | **0,697** | **0,843** | **0,882** |
| P03 | B (7) | 0,694 | 0,761 | 0,764 |
| P04 | B bez f_09 (6) | 0,650 | 0,691 | 0,698 |
| P05 | D (7) | 0,444 | 0,465 | 0,614 |
| P06 | A + C (15) | 0,165 | 0,162 | 0,162 |

![Porovnanie množín prediktorov](results/classification/tuning/predictor_set_screening.png)

Závery:

- **A + C sú čistý šum.** Samotné dosahujú úroveň náhody (≈ 1/7 ≈ 0,16) a ich pridanie k B+D presnosť mierne znižuje (HGB 0,882 → 0,872).
- **Potrebné sú B aj D.** Samotné B stačí na ≈ 0,76, samotné D na ≈ 0,61 (HGB). Až kombinácia dáva 0,88, takže sa navzájom dopĺňajú.
- **f_09 je najdôležitejší jednotlivý atribút.** Jeho vynechaním (P04 vs. P03) presnosť klesne o 6–7 p. b.

Pre ďalšie modelovanie sme zvolili **P02 (B + D, 14 atribútov)**.

## 8. Prediktívne modelovanie

### 8.1 Rozdelenie dát a metóda vyhodnotenia

- **Trénovacia množina (78 400)** slúži na výber atribútov aj ladenie hyperparametrov. Ladí sa **stratifikovanou k-násobnou krížovou validáciou** (`StratifiedKFold`, premiešanie, `random_state=42`). Pri všetkých metódach používame 5 foldov (každý validačný fold má 15 680 pozorovaní).
- **Kritérium výberu** je priemerná validačná presnosť cez foldy. Popri nej sa zaznamenáva vyvážená presnosť, makro F1 a makro AUC (one-vs-rest).
- **Testovacia množina (19 600)** sa pri ladení vôbec nenačítava (skript `classification_experiments.py` s ňou nepracuje). Použije sa iba raz, na finálne vyhodnotenie modelov preučených na celej trénovacej množine s vybranými parametrami (`classification_evaluation.py`).
- Všetko predspracovanie je súčasťou `Pipeline`. Parametre škálovania sa preto v každom folde odhadujú iba z jeho trénovacej časti, bez úniku informácie z validačnej časti.

### 8.2 Prehľad algoritmov a predspracovania špecifického pre algoritmus

Ladili sme štyri klasifikačné metódy z rôznych rodín. Tri ďalšie modely slúžia ako referencie.

| Metóda | Princíp | Predspracovanie | Ladené parametre (priestor) |
|---|---|---|---|
| **Rozhodovací strom** (CART) | rekurzívne delí priestor osovo rovnobežnými rezmi podľa poklesu nečistoty | žiadne: stromy sú invariantné voči monotónnym transformáciám a mierke | `criterion` {gini, entropy}, `max_depth` {4, 6, 8, 10, 12, 15, 20, bez limitu}, `min_samples_leaf` {1, 5, 20, 50, 100}: úplná mriežka 80 kombinácií |
| **k-NN** | trieda podľa väčšiny (príp. váženej vzdialenosťou) *k* najbližších susedov v euklidovskom priestore | mocninová transformácia B (voliteľná, ladí sa) + **štandardizácia** (nutná, inak by dominovali atribúty s veľkým rozptylom) | `n_neighbors` {5, 15, 25, 51, 101}, `weights` {uniform, distance}, transformácia B {áno, nie}: 20 kombinácií |
| **Gradient boosting** (HistGradientBoosting) | postupne pridáva regresné stromy, každý opravuje chyby predchádzajúcich; atribúty sa **diskretizujú** do ≤ 255 košov (histogramov) | interná diskretizácia, bez škálovania; **early stopping** na 10 % trénovacej časti (20 iterácií bez zlepšenia, max 1000) | `learning_rate` {0,03; 0,06; 0,1; 0,2}, `max_leaf_nodes` {15, 31, 63}, `min_samples_leaf` {20, 50, 100}, `l2_regularization` {0, 1}: náhodný výber 24 zo 72 kombinácií |
| **Neurónová sieť** (MLP) | dopredná sieť s ReLU, optimalizátor Adam, softmax výstup | mocninová transformácia B (voliteľná) + **štandardizácia** (nutná pre stabilné učenie gradientom); early stopping na 10 % (15 epoch bez zlepšenia, max 200), dávka 256 | skryté vrstvy {(64), (128, 64), (256, 128), (128, 128, 64)}, L2 `alpha` {1e-4, 1e-3, 1e-2}, `learning_rate_init` {0,001; 0,003}, transformácia B: náhodný výber 24 zo 48 kombinácií |
| *Majoritný* | vždy najčastejšia trieda | – | – (dolná hranica) |
| *Logistická regresia* | lineárne hranice (multinomiálny softmax) | transformácia B (ladí sa) + štandardizácia | `C` {0,01; 0,1; 1; 10} |
| *QDA* | Gaussovo rozdelenie s vlastnou kovariančnou maticou pre každú triedu, kvadratické hranice | transformácia B (ladí sa) | `reg_param` {0; 0,001; 0,01; 0,05; 0,1; 0,2; 0,3} |

**Mocninová transformácia B** `((1 + x)^0,47 − 1) / 0,47` je rovnaká ako v učiteľskom modeli. Znižuje pravostrannú šikmosť počtov (priemerná |šikmosť| 0,77 → 0,14) a približuje ich normálnemu rozdeleniu. Pri metódach, ktoré pracujú so vzdialenosťami alebo rozdeleniami, sme ju zaradili ako **ladený parameter**, takže o jej použití rozhodla krížová validácia. Atribúty D sa nijako netransformujú, iba štandardizujú.

QDA nie je náhodná voľba referencie. Učiteľ H03 je zmes gaussovských rozdelení a QDA modeluje každú triedu jedným gaussovským rozdelením, teda ide o „zjednodušeného učiteľa“. Porovnanie ukazuje, koľko získajú flexibilné metódy navyše.

### 8.3 Optimalizácia parametrov a postup zlepšovania

1. **Výber atribútov** (kap. 7): porovnanie P01–P06, voľba P02.
2. **Mriežkové (GridSearchCV)** alebo **náhodné (RandomizedSearchCV)** prehľadávanie priestoru parametrov pre každú metódu, s presnosťou v CV ako kritériom. Náhodné prehľadávanie sme použili pri HGB a MLP, kde je jeden beh drahý.
3. Kontrola **preučenia**: pri každej konfigurácii sa ukladá aj presnosť na trénovacích foldoch (okrem k-NN, kde je pri `weights=distance` triviálne 1,0).
4. Preučenie najlepšej konfigurácie na celej trénovacej množine a jednorazové vyhodnotenie na teste.

Počas práce sme upravili aj samotný postup. Implementácia k-NN pôvodne automaticky volila KD-strom, ktorý je v 14 rozmeroch ~30× pomalší ako priamy výpočet vzdialeností (`algorithm="brute"`, výsledky sú identické). HGB a MLP sme najprv ladili s menším rozpočtom (10 náhodných konfigurácií, 3-fold CV) a potom prehľadávanie rozšírili na 24 konfigurácií s 5-fold CV. Porovnanie oboch behov je v kap. 8.4.

### 8.4 Výsledky optimalizácie po metódach

Kompletné tabuľky všetkých konfigurácií sú v `results/classification/tuning/tuning_<metóda>.csv` a súhrn v `tuning_summary.csv` a `best_params.json`.

**Rozhodovací strom (80 konfigurácií, 5-fold).** Hĺbka stromu je hlavný regulátor zložitosti:

| max_depth | 4 | 6 | 8 | 10 | 12 | 15 | 20 | bez limitu |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CV presnosť (validácia), najlepšia konfigurácia | 0,556 | 0,622 | 0,670 | 0,698 | 0,710 | **0,710** | 0,710 | 0,710 |
| presnosť na trénovacích foldoch, tá istá konfigurácia | 0,558 | 0,629 | 0,685 | 0,737 | 0,782 | 0,768 | 0,771 | 0,772 |
| presnosť na trénovacích foldoch, `min_samples_leaf=1` | 0,558 | 0,629 | 0,685 | 0,741 | 0,804 | 0,913 | 0,992 | 1,000 |

![Vplyv hĺbky stromu](results/classification/tuning/tree_depth_curve.png)

Do hĺbky ~12 rastie validačná aj trénovacia presnosť. Ďalej validačná stagnuje na 0,710. Bez obmedzenia veľkosti listu (`min_samples_leaf=1`) trénovacia presnosť rastie až na 100 %, čo je typické **preučenie**: strom si zapamätá trénovacie dáta bez zlepšenia na nových. Minimálna veľkosť listu 20 preto funguje ako regularizácia a drží rozdiel trénovacej a validačnej presnosti okolo 6 p. b. Najlepšia konfigurácia je `gini`, `max_depth=15`, `min_samples_leaf=20`. Strom dosahuje iba ~0,71, pretože hranice učiteľa sú kvadratické a šikmé, kým strom ich musí aproximovať schodovito osovo rovnobežnými rezmi.

**k-NN (20 konfigurácií, 5-fold).** Najlepšie je *k* = 51 s váhovaním vzdialenosťou a s transformáciou B (0,870). Transformácia B zlepšila každú konfiguráciu o 0,75–1,2 p. b., pretože vyrovná mierky šikmých počtov. Malé *k* = 5 je príliš citlivé na šum (0,847), veľké *k* = 101 už príliš vyhladzuje hranice (0,865). Rozdiel uniform/distance je malý (≤ 0,2 p. b.).

**Gradient boosting HGB (24 zo 72 konfigurácií, 5-fold).** Najlepšie je `learning_rate=0,06`, `max_leaf_nodes=15`, `min_samples_leaf=20`, `l2_regularization=1` (0,8863). Prvých 13 konfigurácií je v rozpätí 0,883–0,886, takže metóda je voči nastaveniu robustná. Najlepšie fungujú menšie stromy (15 listov) s L2 regularizáciou; veľké stromy (63 listov) dávajú 0,877–0,882 a vysoká rýchlosť učenia 0,2 0,877–0,881. HGB sa výrazne preúča na trénovacích foldoch (≈ 0,97 vs. 0,89), early stopping však zastaví učenie skôr, než sa validačná presnosť začne zhoršovať.

**Neurónová sieť MLP (24 zo 48 konfigurácií, 5-fold).** Najlepšia je architektúra s dvoma skrytými vrstvami (256, 128), `alpha=0,01`, `learning_rate_init=0,003`, bez transformácie B (0,8869). Rozhodujúca je **kapacita siete**: jedna vrstva so 64 neurónmi dosiahla iba 0,847–0,855, (128, 64) 0,878–0,883, (128, 128, 64) 0,875–0,880 a (256, 128) 0,882–0,887. Tretia vrstva teda nepomáha. Transformácia B nemá pri MLP jednoznačný vplyv: najlepšia konfigurácia ju nepoužíva, najlepšia s transformáciou je horšia iba o 0,1 p. b. (0,8860). Štandardizácia a nelineárne vrstvy si so šikmosťou počtov poradia aj samy. Silnejšia L2 regularizácia (`alpha=0,01`) a early stopping držia rozdiel trénovacej a validačnej presnosti na ~6 p. b.

**Porovnanie s prvým behom.** S menším rozpočtom (10 konfigurácií, 3-fold) sme dostali CV presnosť HGB 0,8833 a MLP 0,8807, teda HGB bol mierne vpredu. Po rozšírení na 24 konfigurácií s 5-fold CV sa zlepšili oba modely (HGB 0,8863, MLP 0,8869) a poradie sa otočilo. Časť zlepšenia je spôsobená aj tým, že pri 5 foldoch sa každý model učí na 80 % namiesto 67 % trénovacích dát. Rozdiel medzi HGB a MLP v CV (0,06 p. b.) je výrazne menší ako smerodajná odchýlka foldov (≈ 0,0033). Na testovacej množine sa výsledok MLP nezmenil (0,895) a HGB je mierne nižší (0,889 → 0,886, v rámci intervalu spoľahlivosti). Väčší rozpočet teda priniesol stabilnejší odhad a iný výber modelu, nie veľký skok v presnosti.

**Referenčné modely.** Logistická regresia (lineárne hranice) dosiahla 0,716 a jej výsledok takmer nezávisí od `C`. QDA dosiahla 0,843 pri prakticky nulovej regularizácii; trénovacia a validačná presnosť sú takmer rovnaké (0,845 / 0,843), takže QDA sa nepreúča, je však **obmedzená predpokladom jedného Gaussovho rozdelenia na triedu**. Obe referencie profitovali z transformácie B.

## 9. Vyhodnotenie prediktívnych modelov

Každý model bol s vybranými parametrami preučený na celej trénovacej množine (78 400) a raz vyhodnotený na trénovacej aj testovacej množine (19 600). Skript: `classification_evaluation.py`, výstupy v `results/classification/evaluation/`.

### 9.1 Súhrnná tabuľka otestovaných modelov

| Model | Vybrané parametre | CV presnosť | Train presnosť | **Test presnosť** (95 % IS) | Senzitivita (makro) | Špecifickosť (makro) | F1 (makro) | AUC (makro) | Kappa | Chyby / 10 000 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Majoritný | – | 0,167 | 0,167 | 0,167 (0,161–0,172) | 0,143 | 0,857 | 0,041 | 0,500 | 0,000 | 8 333 |
| Logistická regresia | C = 1, transf. B | 0,716 | 0,716 | 0,717 (0,711–0,723) | 0,715 | 0,953 | 0,713 | 0,946 | 0,669 | 2 832 |
| Rozhodovací strom | gini, hĺbka 15, list ≥ 20 | 0,710 | 0,771 | 0,716 (0,710–0,722) | 0,716 | 0,953 | 0,714 | 0,931 | 0,668 | 2 840 |
| QDA | reg_param = 0,001, transf. B | 0,843 | 0,845 | 0,837 (0,832–0,843) | 0,835 | 0,973 | 0,835 | 0,982 | 0,810 | 1 626 |
| k-NN | k = 51, distance, transf. B | 0,870 | 1,000 | 0,872 (0,867–0,877) | 0,867 | 0,979 | 0,870 | 0,988 | 0,850 | 1 278 |
| Gradient boosting (HGB) | lr 0,06, 15 listov, list ≥ 20, L2 = 1 | 0,886 | 0,969 | 0,886 (0,882–0,891) | 0,884 | 0,981 | 0,885 | 0,991 | 0,867 | 1 138 |
| **Neurónová sieť (MLP)** | (256, 128), α = 0,01, lr 0,003, bez transf. | **0,887** | 0,959 | **0,895** (0,891–0,900) | 0,894 | 0,982 | 0,894 | 0,993 | 0,878 | 1 047 |

95 % interval spoľahlivosti testovacej presnosti je odhadnutý bootstrapom (1 000 opakovaní). Kompletné metriky (vrátane log-loss, vyváženej presnosti a časov učenia/predikcie) sú v `metrics_summary.csv` a prehľad parametrov v `model_overview.csv`.

![Presnosť na trénovacej a testovacej množine](results/classification/evaluation/train_test_accuracy.png)

**Interpretácia:**

- **Všetky modely sú ďaleko nad referenciou** (majoritný 0,167). Najlepšie modely správne zaradia ~89–90 % testovacích pozorovaní, s kappa ≈ 0,87–0,88 („takmer dokonalá“ zhoda podľa Landisa a Kocha).
- **CV odhad zodpovedá testu.** Rozdiel CV a testovacej presnosti je pri všetkých modeloch ≤ 1 p. b., takže ladenie nebolo preučené na validačné foldy a CV je spoľahlivý odhad výkonu na nových dátach.
- **Trénovacia vs. testovacia presnosť:** k-NN (váhovanie vzdialenosťou) má na trénovacej množine triviálne 100 %, pretože každý bod je sám sebe najbližším susedom. HGB (0,969 vs. 0,886) a strom (0,771 vs. 0,716) sa preúčajú výraznejšie, MLP menej (0,959 vs. 0,895). Logistická regresia a QDA majú trénovaciu a testovaciu presnosť takmer rovnakú; ich limitom je tvar hraníc (príliš jednoduchý model), nie preučenie.
- **Poradie metód zodpovedá zložitosti hraníc učiteľa:** lineárna (0,72) < osovo rovnobežné rezy stromu (0,72) < jedna Gaussovka na triedu, QDA (0,84) < flexibilné metódy k-NN / HGB / MLP (0,87–0,90).

### 9.2 Výber najlepšieho modelu a štatistické porovnanie

Výberové pravidlo bolo stanovené vopred: **najvyššia presnosť v CV**. Podľa neho bola vybraná **neurónová sieť MLP** (CV 0,8869 vs. HGB 0,8863; rozdiel je výrazne menší ako smerodajná odchýlka foldov ≈ 0,003). Testovacia množina tento výber potvrdila: MLP je na teste o 0,9 p. b. lepší ako HGB. Najlepší model sme s ostatnými porovnali **McNemarovým testom** (presný binomický test nezhodných predikcií, `mcnemar_vs_best.csv`):

| Porovnanie | Správne iba MLP | Správne iba druhý | p-hodnota |
|---|---:|---:|---:|
| MLP vs. HGB | 990 | 812 | < 0,001 |
| MLP vs. k-NN | 1 264 | 812 | < 0,001 |
| MLP vs. QDA | 1 923 | 789 | < 0,001 |
| MLP vs. logistická regresia | 4 260 | 762 | < 0,001 |
| MLP vs. strom | 4 225 | 712 | < 0,001 |

MLP je štatisticky významne lepší ako všetky ostatné modely vrátane HGB (p ≈ 3 · 10⁻⁵). Rozdiel oproti HGB je však prakticky malý (91 chýb na 10 000 záznamov) a modely sa líšia iba na 9 % testovacích pozorovaní. HGB je preto plnohodnotná alternatíva. Pre nasadenie hovorí v prospech MLP aj rýchlosť: predikcia 19 600 záznamov trvá 0,4 s oproti 12,9 s pri HGB (~30× rýchlejšie), hoci učenie je pomalšie (256 s vs. 154 s). Uložené sú modely MLP (víťaz) a rozhodovací strom (kvôli interpretácii).

### 9.3 Kontingenčné tabuľky, senzitivita a špecifickosť po triedach

![Normované kontingenčné tabuľky](results/classification/evaluation/confusion_matrices_test.png)

Kontingenčná tabuľka MLP na testovacej množine (počty; riadky = skutočná trieda, stĺpce = predikovaná; graf `confusion_counts_test_mlp.png`):

| | pred 0 | pred 1 | pred 2 | pred 3 | pred 4 | pred 5 | pred 6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **0** | **1 968** | 97 | 37 | 15 | 9 | 28 | 128 |
| **1** | 24 | **2 604** | 26 | 35 | 2 | 41 | 73 |
| **2** | 33 | 51 | **2 902** | 61 | 47 | 121 | 53 |
| **3** | 13 | 66 | 48 | **2 649** | 58 | 61 | 13 |
| **4** | 11 | 6 | 40 | 68 | **2 418** | 20 | 10 |
| **5** | 50 | 64 | 105 | 104 | 27 | **2 086** | 87 |
| **6** | 121 | 73 | 43 | 13 | 6 | 65 | **2 920** |

Metriky po triedach (test):

| Trieda | Senzitivita MLP | Špecifickosť MLP | AUC MLP | Senzitivita HGB | Špecifickosť HGB | AUC HGB |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0,862 | 0,985 | 0,992 | 0,873 | 0,988 | 0,994 |
| 1 | 0,928 | 0,979 | 0,994 | 0,911 | 0,982 | 0,994 |
| 2 | 0,888 | 0,982 | 0,992 | 0,889 | 0,975 | 0,991 |
| 3 | 0,911 | 0,982 | 0,994 | 0,911 | 0,980 | 0,994 |
| 4 | **0,940** | 0,991 | 0,998 | **0,944** | 0,993 | 0,998 |
| 5 | **0,827** | 0,980 | 0,986 | **0,764** | 0,974 | 0,977 |
| 6 | 0,901 | 0,978 | 0,992 | 0,899 | 0,976 | 0,992 |

Pri 7 triedach je špecifickosť prirodzene vysoká (0,98), pretože negatívnych prípadov je pre každú triedu ~85 %. Informatívnejšia je senzitivita:

- **Trieda 4 je najľahšia** (senzitivita 0,94, AUC 0,998). Zodpovedá to popisnej časti: skupina s vysokými hodnotami f_09 je najlepšie oddelená.
- **Trieda 5 je najťažšia** (0,83 pri MLP, 0,76 pri HGB). Zamieňa sa najmä s triedami 2 a 3 (105 a 104 prípadov pri MLP, 197 a 144 pri HGB), čo platí pre všetky modely. Tieto skupiny sa v priestore B+D prekrývajú. Práve v triede 5 je hlavný rozdiel medzi MLP a HGB.
- **Triedy 0 a 6 sa zamieňajú navzájom** (128 a 121 prípadov pri MLP), pri logistickej regresii až 20 % triedy 0.

### 9.4 ROC krivky a AUC

![ROC krivky](results/classification/evaluation/roc_curves_test.png)

Vľavo sú makro-priemerné ROC krivky (one-vs-rest) všetkých modelov, vpravo krivky jednotlivých tried pre MLP. Najvyššie AUC majú MLP (0,993), HGB (0,991) a k-NN (0,988). AUC je vysoké aj pri modeloch s presnosťou ~0,72 (logistická regresia 0,946), pretože hodnotí poradie pravdepodobností jedna-proti-ostatným, nie konečné zaradenie do jednej zo 7 tried. Najnižšie AUC má pri MLP trieda 5 (0,986), čo je v súlade s jej najnižšou senzitivitou.

### 9.5 Dôležitosť atribútov vo finálnom modeli

**Permutačná dôležitosť (MLP, test)** udáva pokles presnosti po náhodnom premiešaní hodnôt atribútu (5 opakovaní, vzorka 5 000):

| Atribút | f_09 | f_24 | f_23 | f_08 | f_25 | f_28 | f_07 | f_12 | f_22 | f_10 | f_26 | f_13 | f_11 | f_27 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Pokles presnosti | 0,151 | 0,111 | 0,105 | 0,105 | 0,104 | 0,104 | 0,101 | 0,101 | 0,096 | 0,088 | 0,070 | 0,055 | 0,053 | 0,051 |

![Permutačná dôležitosť](results/classification/evaluation/permutation_importance_mlp.png)

f_09 je opäť najdôležitejší. Na rozdiel od jednorozmernej vzájomnej informácie (kap. 7), podľa ktorej sú atribúty D slabé, sa však **každý atribút D podieľa na presnosti 5–11 p. b.** a šesť zo siedmich je v prvej desiatke. MLP teda výrazne využíva viacrozmernú (kovariančnú) štruktúru D, ktorú jednorozmerné miery nezachytia. To vysvetľuje, prečo sú B a D potrebné spolu, a zároveň prečo strom s osovo rovnobežnými rezmi zaostáva.

**Rozhodovací strom** delí najprv podľa `f_09 ≤ 11,5`, potom podľa `f_07 ≤ 5,5`, `f_12` a `f_10` (`tree_rules_top.txt`, `tree_top_levels.png`). Už horné úrovne dávajú čitateľné pravidlá. Napríklad **ak f_09 > 15,5 a f_08 ≤ 4,5, potom trieda 4** platí pre 8,4 % trénovacích pozorovaní s čistotou 91 %, čo zodpovedá vysokej senzitivite triedy 4. Pravidlo **f_09 > 11,5, f_08 > 4,5 a f_12 ≤ 7,5 → trieda 3** má čistotu 68 %. Podľa Gini dôležitosti pripadá ~85 % na atribúty B a atribúty D sa objavujú až v hlbších úrovniach (najdôležitejší f_23, 0,034). Strom osovo rovnobežnými rezmi nezachytí kovariančnú štruktúru D. Preto je výrazne slabší ako HGB, ktorý kombinuje stovky stromov, aj ako MLP, ktorá vie modelovať šikmé hranice.

![Horné úrovne rozhodovacieho stromu](results/classification/evaluation/tree_top_levels.png)

### 9.6 Kde klasifikátory chybujú: istota učiteľa

Pomocou uloženého učiteľského modelu H03 sme pre každé testovacie pozorovanie vypočítali jeho istotu (maximálnu skupinovú posteriornú pravdepodobnosť) a presnosť klasifikátorov sme rozdelili podľa nej (`accuracy_by_teacher_confidence.csv`):

| Istota učiteľa | Počet (test) | MLP | HGB | k-NN | QDA | Strom |
|---|---:|---:|---:|---:|---:|---:|
| ≤ 0,5 | 316 | 0,399 | 0,396 | 0,396 | 0,373 | 0,332 |
| 0,5 – 0,7 | 1 492 | 0,567 | 0,540 | 0,547 | 0,517 | 0,417 |
| 0,7 – 0,9 | 2 403 | 0,757 | 0,730 | 0,705 | 0,653 | 0,535 |
| 0,9 – 0,99 | 4 810 | 0,911 | 0,899 | 0,865 | 0,823 | 0,663 |
| > 0,99 | 10 578 | **0,980** | **0,980** | 0,974 | 0,945 | 0,835 |

![Presnosť podľa istoty učiteľa](results/classification/evaluation/accuracy_by_teacher_confidence.png)

Pri jednoznačne zaradených pozorovaniach (54 % testu) dosahujú MLP a HGB **98 %**. Chyby sú sústredené tam, kde si nie je istý ani učiteľ: pozorovania s istotou ≤ 0,9 tvoria 21 % testu, no pripadá na ne 69 % chýb MLP a 68 % chýb HGB. Tieto pozorovania ležia na hraniciach prekrývajúcich sa gaussovských skupín, kde je zaradenie neisté už zo samotnej podstaty dát. Zvyšné chyby sú teda prevažne „rozumné“ a nejde o zlyhanie modelu.

### 9.7 Prepočet na ekonomické ukazovatele (hypotetický scenár)

Predpokladajme nasadenie na 100 000 nových záznamov a jednotnú cenu chybného zaradenia 5 €:

| Model | Chybovosť (test) | Chybných zaradení | Náklady | Úspora oproti stromu |
|---|---:|---:|---:|---:|
| Majoritný | 83,3 % | 83 327 | 416 600 € | – |
| Rozhodovací strom | 28,4 % | 28 398 | 142 000 € | 0 € |
| QDA | 16,3 % | 16 260 | 81 300 € | 60 700 € |
| k-NN | 12,8 % | 12 781 | 63 900 € | 78 100 € |
| HGB | 11,4 % | 11 383 | 56 900 € | 85 100 € |
| MLP | 10,5 % | 10 474 | 52 400 € | 89 600 € |

Výpočet: náklady = 100 000 × (1 − presnosť) × 5 €. Pri nerovnakých cenách zámen by sa namiesto chybovosti použila celá kontingenčná tabuľka vynásobená maticou nákladov (napr. drahšia zámena tried 5 ↔ 2/3). Zároveň možno využiť istotu modelu: pozorovania s nízkou predikovanou pravdepodobnosťou poslať na manuálnu kontrolu, čím sa za cenu kontroly ~20 % záznamov odstráni väčšina chýb.

## 10. Nasadenie

Produkčné nasadenie (API, používateľské rozhranie, monitorovanie) **v rámci zadania nerealizujeme**. Dáta sú anonymizované a syntetické, nemajú skutočného používateľa a cieľ klasifikácie je pseudooznačenie, nie overená skutočnosť. Riešenie je však pripravené na použitie: všetky finálne modely sú uložené v `models/` a dajú sa použiť na nové pozorovania s rovnakou schémou atribútov (načítať iba dôveryhodné súbory joblib).

### 10.1 Popisný model

Praktickým výstupom sú uložené modely `final_kmeans.joblib`, `final_gmm.joblib` a `final_hierarchical_h03.joblib` a export označených množín. Model H03 sa dá použiť na priradenie nových pozorovaní. Príklad inferencie z koreňového adresára:

```python
import sys
from pathlib import Path
import joblib
import pandas as pd

sys.path.insert(0, str(Path('src').resolve()))
from hierarchical_em import transform

bundle = joblib.load('models/final_hierarchical_h03.joblib')
model = bundle['model']
frame = pd.read_csv('data/raw/data.csv').head(10)
b, d = transform(frame)
labels = model.predict_group(b, d)
probabilities = model.predict_group_proba(b, d)
print(labels)
print(probabilities)
```

Pri finálnych skupinách sa používa `predict_group()`, nie historické `predict()`, ktoré mapuje jediný najpravdepodobnejší komponent na nadradenú skupinu. `predict_group_proba()` vracia sedem súčtov posteriorných pravdepodobností. Finálny export používa rovnaké pravidlo súčtu.

### 10.2 Klasifikátor

- **Uložené modely:** `models/classification_mlp.joblib` (víťaz podľa CV) a `models/classification_tree.joblib` (interpretovateľný model). Každý súbor obsahuje celý `Pipeline` vrátane predspracovania, zoznam vstupných atribútov a parametre.
- **Použitie na nové dáta** s rovnakou schémou atribútov (načítať iba dôveryhodný joblib súbor):

```python
import sys
import joblib
import pandas as pd

sys.path.insert(0, "src")  # pipeline odkazuje na funkciu power_b z classification_common
bundle = joblib.load("models/classification_mlp.joblib")
frame = pd.read_csv("data/raw/data.csv").head(10)
labels = bundle["pipeline"].predict(frame[bundle["features"]])
probabilities = bundle["pipeline"].predict_proba(frame[bundle["features"]])
```

- **Výhoda oproti učiteľovi:** klasifikátor nepotrebuje opakovať EM algoritmus ani pevné šablóny komponentov. Pri skutočnom nasadení by bolo potrebné sledovať rozdelenie vstupných atribútov (data drift) a pri zmene preučiť najprv zhlukovanie a potom klasifikátor. Výsledky by sa mali priebežne overovať na vzorke ručne skontrolovaných záznamov.

## 11. Obmedzenia

- Bez referenčných označení nie je možné zmerať skutočnú presnosť zhlukovania ani potvrdiť správnosť siedmich tried. Cieľ klasifikácie je preto **pseudooznačenie** z modelu H03; presnosť klasifikátora znamená zhodu s učiteľom, nie správnosť voči skutočným skupinám.
- ARI medzi opakovanými behmi meria stabilitu, nie zhodu s neznámou skutočnosťou.
- Posteriorné pravdepodobnosti sú podmienené predpokladmi modelu a nie sú empiricky kalibrovanou presnosťou.
- Sedem skupín, šesť komponentov na skupinu a pevné šablóny sú informované predpoklady; neboli všetky nezávisle objavené. Neobmedzené GMM experimenty poskytujú čiastočné experimentálne potvrdenie štruktúry.
- Transformované celočíselné atribúty sa aproximujú spojitým normálnym rozdelením. Fixné váhy komponentov a blokové kovariancie sú zjednodušenia.
- Nízka geometrická separácia a rozdielne atribútové priestory obmedzujú priame porovnávanie silhouette. BIC a vierohodnosť nie sú priamo porovnateľné naprieč odlišnými transformáciami.
- Testovacia množina bola v popisnej časti použitá pri hodnotení binárnych zhlukovaní. Na ladenie klasifikátorov sa nepoužila.
- Ekonomický prepočet je ilustračný; skutočné náklady chýb nie sú známe.

## 12. Záver

Popisná časť zahŕňa dve základné metódy zhlukovania (K-Means a GMM), ich optimalizáciu a interpretáciu, ako aj rozšírenie na štruktúrovaný hierarchický GMM. Finálny H03 poskytuje sedem relatívne vyvážených skupín, 42 obsadených komponentov a vysokú stabilitu. Výsledkom sú uložené modely, experimentálne tabuľky, vizualizácie a reprodukovateľné sedemtriedne pseudooznačenia.

Klasifikácia siedmich skupín z popisnej časti je dobre riešiteľná. Štyri ladené metódy z rôznych rodín (rozhodovací strom, k-NN, gradient boosting, neurónová sieť) sme porovnali s tromi referenciami. Z 29 atribútov sú relevantné iba B a D (14). Šumové A a C nenesú žiadnu informáciu o cieli a ich pridanie výkon zhoršuje. Najlepší model podľa krížovej validácie, **neurónová sieť MLP, dosahuje na testovacej množine presnosť 0,895 (95 % IS 0,891–0,900), makro AUC 0,993 a kappa 0,88**. Gradient boosting HGB je tesne za ňou (0,886) a rozdiel, hoci štatisticky významný, je prakticky malý. Odhad z krížovej validácie sa s testom zhoduje na menej ako 1 p. b. Pri jednoznačne zaradených pozorovaniach dosahujú oba modely presnosť 98 %. Zostávajúce chyby sú sústredené na hraniciach prekrývajúcich sa skupín (najmä trieda 5 voči 2 a 3), kde si nie je istý ani zhlukovací model. Rozhodovací strom je síce slabší (0,72), ale poskytuje čitateľné pravidlá a potvrdzuje kľúčovú úlohu atribútu f_09.

## 13. Inštalácia a spustenie

Pracovný adresár: koreň projektu. Vstupný súbor musí byť dostupný v `data/raw/data.csv`. Veľké dátové súbory nie sú súčasťou bežného Git checkoutu, ak sú ignorované; treba ich doplniť z pridelených podkladov. Na reprodukciu je možné skontrolovať SHA-256 podľa `label_metadata.json`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

V CMD sa prostredie aktivuje príkazom `.venv\Scripts\activate.bat`.

Úplná reprodukcia popisnej časti v poradí:

```powershell
python src/data_analysis.py
python src/preprocessing.py
python src/kmeans_experiments.py
python src/gmm_experiments.py
python src/clustering_refinement_parallel.py --workers 8 --threads 2
python src/clustering_evaluation.py --workers 8 --threads 2
python src/generate_labels.py --threads 8
python src/advanced_data_analysis.py --workers 8 --threads 2
python src/hierarchical_em_experiments.py --workers 8 --threads 2
python src/hierarchical_evaluation.py --threads 12
```

`hierarchical_em.py` je importovaný modul, nie samostatný experimentálny skript. Počty procesov a vlákien možno prispôsobiť CPU a dostupnej pamäti. Konfigurácia 8 × 2 bola zvolená pre prostredie so 16 logickými procesormi. Skripty podporujúce `--smoke` umožňujú rýchlu kontrolu integrácie s oddelenými výstupmi. Refinement podporuje checkpointy; pri ich odstránení sa musí prepočítať. GMM screening pokračuje z existujúceho `gmm_results.csv`; pri zmene experimentálnych parametrov treba odstrániť starý CSV alebo vypnúť `RESUME`, aby sa nemiešali rôzne nastavenia. Ostatné plné experimenty môžu prepísať vlastné výsledky. Verzie knižníc môžu ovplyvniť numerické výsledky; pre presnú reprodukciu je vhodné uložiť aj `pip freeze` z pôvodného prostredia.

Ak je potrebné iba znovu vytvoriť sedemtriedne označenia, stačí spustiť `hierarchical_evaluation.py` s dostupným vstupným súborom. Pre porovnanie s binárnymi modelmi musia byť dostupné aj ich diagnostické priradenia z `generate_labels.py`.

Prediktívna časť (po vytvorení súborov v `data/processed/hierarchical/`):

```powershell
python src/classification_experiments.py --workers 8      # relevancia, P01–P06, ladenie všetkých metód (5-fold)
python src/classification_evaluation.py --workers 8       # finálne vyhodnotenie, grafy, modely
```

Prepínač `--smoke` spustí rýchlu kontrolu na podvzorke a výstupy zapíše do `results/classification_smoke/` (ignorované v Gite). Celkový čas na 8-jadrovom CPU: ladenie ~3 h (väčšinu času zaberú HGB a MLP), vyhodnotenie ~10 min.

## 14. Štruktúra projektu

```text
.
├── data/
│   ├── raw/data.csv
│   └── processed/                 # binárna referencia + hierarchical/
├── models/                       # uložené finálne modely
├── results/
│   ├── tables/                   # EDA, preprocessing, K-Means, GMM
│   ├── figures/                  # prvotné grafy
│   ├── refinement/               # opakované experimenty a ARI
│   ├── clustering_evaluation/    # profily a stabilita kandidátov
│   ├── final_clustering/         # binárne referenčné modely
│   ├── advanced_analysis/        # transformácie a štruktúra D
│   ├── hierarchical_em/          # porovnanie H01–H03
│   ├── final_hierarchical/       # finálne metriky a vizualizácie
│   └── classification/
│       ├── tuning/               # relevancia atribútov, výber prediktorov, ladenie parametrov
│       └── evaluation/           # metriky train/test, kontingenčné tabuľky, ROC, dôležitosť
├── src/
│   ├── data_analysis.py
│   ├── preprocessing.py
│   ├── kmeans_experiments.py
│   ├── gmm_experiments.py
│   ├── clustering_refinement_parallel.py
│   ├── clustering_evaluation.py
│   ├── generate_labels.py
│   ├── advanced_data_analysis.py
│   ├── hierarchical_em.py
│   ├── hierarchical_em_experiments.py
│   ├── hierarchical_evaluation.py
│   ├── classification_common.py       # spoločné definície klasifikácie (pipeline, priestory parametrov)
│   ├── classification_experiments.py  # relevancia, výber prediktorov, ladenie (iba train)
│   └── classification_evaluation.py   # finálne vyhodnotenie na train a test
├── .gitignore
├── requirements.txt
└── README.md
```

| Výstup | Umiestnenie |
|---|---|
| Základné štatistiky a parametre screeningu | `results/tables/` |
| Stabilita a porovnanie kandidátov | `results/refinement/refinement_summary.csv`, `results/clustering_evaluation/evaluation_summary.csv` |
| Štruktúra spojitých komponentov | `results/advanced_analysis/D_component_structure.csv` |
| Hard/soft EM | `results/hierarchical_em/runs.csv`, `stability_summary.csv` |
| Finálne metriky, profily, asociácie | `results/final_hierarchical/` |
| Diagnostické priradenia a posteriorné pravdepodobnosti | `results/final_hierarchical/train_assignments.csv`, `test_assignments.csv` |
| Relevancia atribútov, porovnanie P01–P06 | `results/classification/tuning/attribute_relevance.*`, `predictor_set_screening.*` |
| Všetky ladené konfigurácie | `results/classification/tuning/tuning_<metóda>.csv` |
| Vybrané parametre | `results/classification/tuning/best_params.json`, `tuning_summary.csv` |
| Metriky train/test, po triedach | `results/classification/evaluation/metrics_summary.csv`, `per_class_metrics.csv` |
| Kontingenčné tabuľky | `results/classification/evaluation/confusion_<split>_<metóda>.csv`, `confusion_matrices_test.png` |
| ROC, McNemar, permutačná dôležitosť | `results/classification/evaluation/roc_curves_test.png`, `mcnemar_vs_best.csv`, `permutation_importance_mlp.*` |
| Pravidlá stromu | `results/classification/evaluation/tree_rules_top.txt`, `tree_top_levels.png` |
| Modely | `models/classification_mlp.joblib`, `models/classification_tree.joblib` |

Diagnostické súbory jednotlivých pozorovaní, datasety a checkpointy sa generujú lokálne a nie sú sledované v Gite. Zdrojové kódy, agregované tabuľky, grafy a finálne modely (`models/*.joblib`) sú súčasťou repozitára.
