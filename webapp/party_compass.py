"""Stranački kompas (/stranacki-kompas): what the main parties stand for, and a
questionnaire that compares a reader's answers with the parties' positions.

Curated, not election data. A position is a number from -2 (the party clearly
disagrees with the statement) to 2 (clearly agrees), and comes from one of two
kinds of evidence, never from a guess:

* **ches**: the Chapel Hill Expert Survey 2024, where political scientists rate
  each party (eight of ours). Wherever CHES covers the question and the party,
  its figure is used, and a quote from the party only illustrates it.
* **izvor**: the party's own programme, site or statement, for parties and
  questions CHES does not cover. 2 / -2 = said outright, 1 / -1 = said partly or
  with reservations, 0 = an explicit middle. The number is our reading of the
  quote, which is shown next to it.

A party with no known position on a question is left out of that comparison.
See docs/pages-analytics.md (Aktualno) for the rules and the gaps.
"""
from flask import jsonify

from webapp.core import app, static_cache

CHECKED = '2026-12-19'          # when the sources were last read

# key: (title, url)
SOURCES = {
    'ches': ('Chapel Hill Expert Survey 2024. (Rovny i dr., Electoral Studies 97, 2025.)', 'https://doi.org/10.1016/j.electstud.2025.102981'),
    'hdz': ('HDZ: Za jedno. Za sve izazove, unutarstranački program, 2024.', 'https://www.hdz.hr/userfiles/pdf/Unutarstrana%C4%8Dki_2024/Program_Za_sve_izazove_2024.pdf'),
    'sdp-2026': ('Novi list / Hina: konvencija SDP-a, 31. 1. 2026.', 'https://www.novilist.hr/novosti/hrvatska/sdp-obecava-smanjenje-radnog-vremena-hajdas-doncic-nitko-nije-imao-srece-kao-plenkovic/'),
    'sdp-2022': ('tportal: tadašnji predsjednik SDP-a Peđa Grbin o pobačaju, 29. 6. 2022.', 'https://www.tportal.hr/vijesti/clanak/grbin-skupljat-cemo-potpise-zastupnika-da-se-u-ustav-vrati-pravo-na-pobacaj-ako-ne-uspijemo-kroz-sabor-onda-idemo-na-referendum-foto-20220629'),
    'sdp-stanovanje': ('Možemo!: zajednički nacrt stambenog programa SDP-a i Možemo!, 28. 11. 2026.', 'https://mozemo.hr/program-sdp-a-i-mozemo-stanovi-za-stanovanje-a-ne-za-biznis/'),
    'sdp-okvir': ('Net.hr / Hina: osam područja zajedničkog programa SDP-a i Možemo!, 19. 9. 2026.', 'https://net.hr/danas/vijesti/sdp-mozemo-parlamentarni-izbori-857ac981-b40c-11f1-936f-9600040c8f8e'),
    'sdp-okvir-hrana': ('Lika-Express: okvir programa SDP-a i Možemo!, 19. 9. 2026.', 'https://www.lika-express.hr/hrvatska/sdp-i-mozemo-predstavili-okvir-programa-za-iduce-parlamentarne-izbore'),
    'sdp-zagreb': ('Možemo! i SDP: program za Zagreb 2025.', 'https://www.zagreb.mozemo.hr/documents/Mozemo-SDP_Program-za-Zagreb_2025.pdf'),
    'mozemo': ('Možemo!: program za nacionalne izbore 2024.', 'https://mozemo.hr/wp-content/uploads/2024/04/A4-program-2024b.pdf'),
    'most': ('Most: politička deklaracija, 2026.', 'https://most-hrvatska.hr/wp-content/uploads/2026/03/Deklaracija-Most_2026.pdf'),
    'dp': ('DP: politički program, 2024.', 'https://dp.hr/wp-content/uploads/2024/03/Politicki-pogram-Domovinskog-pokreta.pdf'),
    'domino': ('DOMiNO: politički program, 2026.', 'https://strankadomino.hr/wp-content/uploads/2026/04/POLITICKI-PROGRAM-STRANKE-DOM-I-NACIONALNO-OKUPLJANJE.pdf'),
    'drito': ('Drito: brošura stranke', 'https://www.drito.hr/storage/upload/gen_ebooks/DRITO-brosura-A5-141048.pdf'),
    'fokus': ('Fokus: O nama', 'https://fokusnabitno.hr/o-nama/'),
    'fokus-porezi': ('Fokus: Oslobodimo Hrvatsku poreza i birokracije, 2026.', 'https://fokusnabitno.hr/oslobodimo-hrvatsku-poreza-i-birokracije/'),
    'fokus-zdravstvo': ('Fokus: Vedran Jerković o zdravstvu, 2026.', 'https://fokusnabitno.hr/vedran-jerkovic-socijalistima-ce-skociti-tlak-ali-hrvatsko-zdravstvo-treba-privatizirati/'),
    'centar': ('Centar: program', 'https://www.strankacentar.hr/stranka-centar/program/'),
    'centar-vizija': ('Centar: naša vizija', 'https://www.strankacentar.hr/nasa-vizija/'),
    'ids': ('IDS: programska deklaracija', 'https://ids-ddi.com/wp-content/uploads/2024/03/programska_deklaracija.pdf'),
    'sdss': ('SDSS: program, 1997.', 'https://sdss.hr/wp-content/uploads/2022/11/ProgramSDSS-a.pdf'),
    'hns': ('HNS: O nama', 'https://hns.hr/o-nama/'),
    'hns-gospodarstvo': ('HNS: gospodarstvo i poduzetništvo', 'https://hns.hr/teme/gospodarstvo-i-poduzetnistvo/'),
    'hns-migracije': ('HNS: migracije i integracija', 'https://hns.hr/teme/migracije-i-integracija/'),
    'hns-prava': ('HNS: ljudska prava i ravnopravnost', 'https://hns.hr/teme/ljudska-prava-i-ravnopravnost/'),
    'hns-eu': ('HNS: Europska unija i međunarodna suradnja', 'https://hns.hr/teme/europska-unija-i-medunarodna-suradnja/'),
    'hns-okolis': ('HNS: okoliš, klima i energetika', 'https://hns.hr/teme/okolis-klima-i-energetika/'),
    'hns-lokalna': ('HNS: lokalna i regionalna samouprava', 'https://hns.hr/teme/lokalna-i-regionalna-samouprava/'),
    'hns-stanovanje': ('HNS: stanovanje', 'https://hns.hr/teme/stanovanje/'),
    'hns-obrana': ('HNS: obrana i nacionalna sigurnost', 'https://hns.hr/teme/obrana-i-nacionalna-sigurnost/'),
    'hsls': ('HSLS: temeljna načela', 'https://hsls.hr/web/wp-content/uploads/2023/06/Temeljna-nacela-Hrvatske-socijalno-liberalne-stranke.pdf'),
    'hss': ('HSS: statut, 2021.', 'https://hss.hr/wp-content/uploads/2022/09/STATUT-2021.pdf'),
    'hsu': ('HSU: program (pisan prije ulaska u EU)', 'https://hsu.hr/program-stranke/'),
    'hs': ('Hrvatski suverenisti: programske smjernice', 'https://suverenisti.hr/'),
    'sabor-stan-1': ('Dnevnik.hr / Hina: ministar Branko Bačić o priuštivom stanovanju, 25. 2. 2026.', 'https://dnevnik.hr/vijesti/hrvatska/sabor-oporba-propituje-priustivo-stanovanje-hdz-to-je-povijesni-iskorak---965794.html'),
    'sabor-stan-2': ('Dnevnik.hr / Hina: saborska rasprava o priuštivom stanovanju, 25. 2. 2026.', 'https://dnevnik.hr/vijesti/hrvatska/sabor-niz-prijedloga-oporbe-i-vladajucih-za-borbu-protiv-stambene-krize---965841.html'),
    'sabor-stan-3': ('Dnevnik.hr / Hina: saborska rasprava o priuštivom stanovanju, 9. 4. 2026.', 'https://dnevnik.hr/vijesti/hrvatska/oporba-stambena-kriza-postala-je-test-ozbiljnosti-ove-drzave---973717.html'),
    'sabor-vojni': ('Dnevnik.hr / Hina: saborska rasprava o vojnom roku, 14. 7. 2025.', 'https://dnevnik.hr/vijesti/hrvatska/sabor-vojni-rok-podrzali-svi-osim-mozemo-centra-i-glas-a---924248.html'),
}

# CHES 2024, Croatia: mean expert ratings, as in CHES_2024_final_v2.csv.
CHES_PARTIES = ('hdz', 'sdp', 'ids', 'sdss', 'most', 'mozemo', 'centar', 'dp')
CHES = {
    'lrecon': (4.60, 3.60, 5.17, 3.00, 6.05, 2.35, 6.37, 6.30),
    'galtan': (6.41, 3.24, 3.00, 3.76, 8.12, 1.24, 3.12, 9.12),
    'eu_position': (6.80, 6.55, 6.68, 6.28, 4.05, 6.32, 6.35, 3.42),         # 1-7
    'spendvtax': (4.62, 3.38, 5.14, 3.00, 6.25, 1.88, 6.25, 6.25),
    'redistribution': (4.47, 3.12, 4.88, 2.92, 5.35, 2.18, 5.76, 6.00),
    'deregulation': (5.56, 4.00, 5.88, 4.11, 6.25, 2.89, 6.89, 6.12),
    'protectionism': (4.80, 4.40, 3.60, 4.75, 7.00, 5.40, 3.20, 6.60),
    'samesex_marriage': (6.25, 2.25, 2.50, 3.20, 8.75, 0.50, 2.12, 9.75),
    'religious_principles': (6.86, 2.43, 2.60, 4.00, 7.71, 1.14, 1.57, 9.14),
    'immigrate_policy': (5.35, 4.18, 3.93, 4.40, 8.71, 2.53, 3.92, 9.24),
    'ethnic_minorities': (4.60, 3.20, 1.40, 0.20, 8.40, 1.10, 2.60, 9.40),
    'nationalism': (5.80, 3.40, 1.40, 2.60, 8.80, 0.20, 1.80, 9.80),
    'environment': (4.12, 3.25, 3.00, 3.83, 5.33, 0.56, 3.25, 6.75),
    'regions': (7.00, 3.60, 1.55, 1.78, 3.70, 1.80, 2.50, 6.50),
    'civlib_laworder': (6.00, 3.50, 3.00, 3.10, 8.00, 1.40, 2.20, 9.00),
    'people_v_elite': (1.67, 3.33, 2.60, 2.80, 8.83, 5.00, 2.83, 6.50),
    'eu_russia': (1.83, 4.67, 4.80, 5.67, 2.67, 6.17, 4.80, 0.83),
}

# The statements. `ches`: (variable, direction), direction -1 where a high CHES
# figure means disagreeing with the statement. `evidence`: party -> (position,
# quote, source, page); the position is None where CHES gives it.
QUESTIONS = [
    {'key': 'porezi', 'topic': 'Gospodarstvo', 'text': 'Poreze treba smanjiti, čak i ako zato ostane manje novca za javne usluge.', 'short': 'Niži porezi', 'ches': ('spendvtax', 1), 'evidence': {
        'hdz': (None, 'Nastavit ćemo administrativno i porezno rasterećivati građane i gospodarstvo', 'hdz', 18),
        'most': (None, 'minimiziranje poreznog opterećenja s naglaskom na maksimalno rasterećenje rada', 'most', 13),
        'centar': (None, 'jedinstvenu stopu od 10 % poreza na dohodak', 'centar', None),
        'domino': (1, 'smanjenje poreza za male i srednje poduzetnike', 'domino', 14),
        'fokus': (2, 'zalaže za manje poreze i regulacije te manji i učinkovitiji javni sektor', 'fokus', None),
        'hns': (1, 'smanjenje poreza na dohodak i doprinosa na plaće', 'hns-gospodarstvo', None)}},
    {'key': 'preraspodjela', 'topic': 'Gospodarstvo', 'text': 'Država treba više uzimati od bogatijih, primjerice porezom na imovinu i kapital, kako bi smanjila nejednakost.', 'short': 'Preraspodjela bogatstva', 'ches': ('redistribution', -1), 'evidence': {
        'sdp': (None, 'progresivno oporezivanje praznih nekretnina i viška nekretninskog bogatstva', 'sdp-stanovanje', None),
        'mozemo': (None, 'progresivan sustav koji oporezuje bogatstvo i imovinu', 'mozemo', 69),
        'dp': (None, 'Ukinuti progresivno oporezivanje rada', 'dp', 16),
        'fokus': (-1, 'ova vlada uvela porez na ekstraprofit, porez na nekretnine', 'fokus-porezi', None)}},
    {'key': 'regulacija', 'topic': 'Gospodarstvo', 'text': 'Država se treba manje miješati u gospodarstvo i imati manje propisa za poduzetnike.', 'short': 'Manje države u gospodarstvu', 'ches': ('deregulation', 1), 'evidence': {
        'most': (None, 'Država treba imati u vlasništvu samo ona poduzeća koja opskrbljuju društvo nužnim javnim dobrima', 'most', 12),
        'drito': (1, 'Drito nije pobornik ideja da se pukim administrativnim intervencijama može stvoriti blagostanje', 'drito', 10),
        'fokus': (2, 'zalaže za manje poreze i regulacije te manji i učinkovitiji javni sektor', 'fokus', None),
        'hns': (1, 'digitalni alati i jednostavniji postupci za mala i srednja poduzeća', 'hns-gospodarstvo', None),
        'hsls': (1, 'Polazeći od liberalnog načela korektivne i subsidijarne funkcije države', 'hsls', 2)}},
    {'key': 'zdravstvo', 'topic': 'Gospodarstvo', 'text': 'U obveznom zdravstvenom osiguranju HZZO treba dobiti privatnu konkurenciju.', 'short': 'Konkurencija HZZO-u', 'evidence': {
        'most': (2, 'Potrebno je konačno prepoznati značaj konkurencije u obveznom zdravstvenom osiguranju', 'most', 16),
        'dp': (2, 'potrebno je šire uvođenje više različitih osiguravajućih društava', 'dp', 25),
        'centar': (2, 'omogućivanjem izbora između HZZO-a i uvedene konkurencije', 'centar', None),
        'fokus': (2, 'otvoriti zdravstveni sustav privatnoj konkurenciji po uzoru na Nizozemsku', 'fokus-zdravstvo', None),
        'sdp': (-1, 'jačanja javnog zdravstvenog sustava', 'sdp-okvir', None),
        'mozemo': (-1, 'javna sredstva u zdravstvu usmjeravat ćemo primarno na ulaganja u kapacitete i opremu javnog zdravstva', 'mozemo', 42),
        'domino': (-1, 'Očuvanje javnog zdravstva koje mora biti dostupno', 'domino', 10)}},
    {'key': 'stanovanje', 'topic': 'Gospodarstvo', 'text': 'Država treba graditi mnogo javnih stanova za najam i trajno ih zadržati u javnom vlasništvu.', 'short': 'Javni stanovi za najam', 'evidence': {
        'sdp': (2, 'trajno bi zabranili rasprodaju javnih stanova', 'sdp-stanovanje', None),
        'mozemo': (2, 'trajno bi zabranili rasprodaju javnih stanova', 'sdp-stanovanje', None),
        'hdz': (1, 'U tom roku trebamo aktivirati 9000 stanova (za priuštivi najam)', 'sabor-stan-1', None),
        'dp': (1, 'stambenog zbrinjavanja putem dugoročnog najma i ulaganjem u vlastitu stanogradnju', 'dp', 4),
        'ids': (1, 'država, projektant i izvođač čine jedan integrirani tim', 'sabor-stan-2', None),
        'sdss': (1, 'Kroz POS je izgrađeno oko devet tisuća stambenih jedinica, što nije dovoljno', 'sabor-stan-3', None),
        'hns': (1, 'nastavak programa izgradnje priuštivih stanova', 'hns-stanovanje', None),
        'hsls': (-1, 'Model u kojem je država glavni investitor, upravitelj i graditelj stanova uglavnom rezultira većima cijenama i produljenim rokovima gradnje', 'sabor-stan-3', None)}},
    {'key': 'domaci', 'topic': 'Gospodarstvo', 'text': 'Domaće proizvođače treba štititi od strane konkurencije, čak i ako zbog toga cijene budu više.', 'short': 'Zaštita domaćih proizvođača', 'ches': ('protectionism', 1), 'evidence': {
        'sdp': (None, 'povećanje domaće proizvodnje hrane', 'sdp-okvir-hrana', None),
        'dp': (None, 'Država će definirati okvir za zaštitu minimalnog udjela domaćeg prehrambenog proizvoda na policama trgovačkih lanaca', 'dp', 18),
        'domino': (1, 'kako bi se smanjila ovisnost o uvozu hrane', 'domino', 18),
        'hsu': (1, 'čuvajmo, proizvodimo, stvarajmo, prodajmo, kupujmo Hrvatsko', 'hsu', None)}},
    {'key': 'klima', 'topic': 'Gospodarstvo', 'text': 'Okoliš treba štititi i kada to usporava gospodarski rast.', 'short': 'Okoliš ispred rasta', 'ches': ('environment', -1), 'evidence': {
        'sdp': (None, 'energetsku samostalnost i zelenu transformaciju', 'sdp-okvir', None),
        'hdz': (None, 'HDZ će biti predvodnik u zelenoj tranziciji', 'hdz', 22),
        'most': (None, 'Zelena tranzicija ne smije biti ideološka floskula', 'most', 22),
        'centar': (None, 'Gospodarski rast nikako ne smije biti nauštrb zaštite okoliša', 'centar', None),
        'drito': (1, 'naše najveće i neprocjenjivo blago koje treba štititi Ustavom', 'drito', 12),
        'hns': (1, 'ubrzanje razvoja obnovljivih izvora', 'hns-okolis', None),
        'hss': (1, 'prijelaz na obnovljive izvore energije', 'hss', None)}},
    {'key': 'pobacaj', 'topic': 'Društvo', 'text': 'Žena treba imati pravo na pobačaj na vlastiti zahtjev, i on treba biti dostupan u javnim bolnicama.', 'short': 'Pravo na pobačaj', 'evidence': {
        'sdp': (2, 'Pravo žene na izbor je temeljno ljudsko pravo za koje će se SDP boriti', 'sdp-2022', None),
        'mozemo': (2, 'Osigurat ćemo dostupan, siguran i besplatan pobačaj', 'mozemo', 79),
        'centar': (2, 'ljudska, osobna (uključujući reproduktivna) politička i civilna prava i slobode', 'centar', None),
        'most': (-1, 'Most se zalaže i za načelo nepovredivosti ljudskog života i ljudskog tijela', 'most', 8),
        'dp': (-2, 'DP se zalaže za zaštitu života od začeća do prirodne smrti u najvećoj mogućoj mjeri', 'dp', 6),
        'hs': (-2, 'Štitimo život od začeća do naravne smrti', 'hs', None)}},
    {'key': 'istospolni', 'topic': 'Društvo', 'text': 'Istospolni parovi trebaju imati ista prava kao i ostali, uključujući brak i posvajanje djece.', 'short': 'Prava istospolnih parova', 'ches': ('samesex_marriage', -1), 'evidence': {
        'mozemo': (None, 'Omogućit ćemo pravo na udomljavanje i posvajanje istospolnim parovima', 'mozemo', 37),
        'most': (None, 'braka kao zajednice u kojoj su muž i žena', 'most', 10),
        'dp': (None, 'homoseksualnim parovima ne smije odobravati ni usvajanje niti udomljavanje djece, bez iznimki', 'dp', 6)}},
    {'key': 'vjera', 'topic': 'Društvo', 'text': 'Politika i zakoni trebaju se oslanjati na kršćanske vrijednosti.', 'short': 'Kršćanske vrijednosti u politici', 'ches': ('religious_principles', 1), 'evidence': {
        'hdz': (None, 'domoljubnim, demokršćanskim i narodnjačkim vrijednostima', 'hdz', 6),
        'most': (None, 'ukorijenjene u kršćanskom svjetonazoru', 'most', 3),
        'centar': (None, 'sekularnost i laičnost države', 'centar', None),
        'ids': (None, 'zalaže za odvojenost države od crkve', 'ids', 6),
        'domino': (1, 'Razum, vjera i vladavina prava', 'domino', 4),
        'hs': (2, 'Štitimo život od začeća do naravne smrti, a obitelj držimo temeljem hrvatskog društva', 'hs', None)}},
    {'key': 'useljavanje', 'topic': 'Društvo', 'text': 'Useljavanje i dolazak stranih radnika treba znatno strože ograničiti.', 'short': 'Strože useljavanje', 'ches': ('immigrate_policy', 1), 'evidence': {
        'hdz': (None, 'borbi protiv ilegalnih migracija', 'hdz', 11),
        'mozemo': (None, 'Produžit ćemo trajanje radnih dozvola na 3 godine', 'mozemo', 85),
        'dp': (None, 'zaustavljanju ilegalnih migracija i na kontroliranom useljavanju stranih radnika', 'dp', 3),
        'domino': (2, 'kriteriji za ostvarivanje prava na privremeni rad u Republici Hrvatskoj moraju biti značajno strožiji', 'domino', 26),
        'hns': (0, 'Liberalna migracijska politika odbacuje ksenofobiju, ali inzistira na redu, sigurnosti i odgovornosti', 'hns-migracije', None)}},
    {'key': 'manjine', 'topic': 'Društvo', 'text': 'Nacionalnim manjinama treba zadržati ili proširiti posebna prava, uključujući zajamčena mjesta u Saboru.', 'short': 'Posebna prava manjina', 'ches': ('ethnic_minorities', -1), 'evidence': {
        'hdz': (None, 'osigurava ravnopravan položaj pripadnika nacionalnih manjina', 'hdz', 5),
        'dp': (None, 'broj mandata te izborne jedinice treba uskladiti s rezultatima popisa stanovništva', 'dp', 28),
        'domino': (-1, 'Predlaže se reforma prava nacionalnih manjina na posebne izborne liste', 'domino', 28),
        'hns': (1, 'puna ravnopravnost manjina', 'hns-prava', None),
        'hsu': (1, 'razvoj i očuvanje kulturnog i nacionalnog identiteta nacionalnih manjina', 'hsu', None)}},
    {'key': 'identitet', 'topic': 'Društvo', 'text': 'Očuvanje hrvatskog nacionalnog identiteta važnije je od otvorenosti prema drugim kulturama.', 'short': 'Nacionalni identitet na prvom mjestu', 'ches': ('nationalism', 1), 'evidence': {
        'hdz': (None, 'Vjerujemo da moramo štititi i prenositi našu kulturu i identitet budućim generacijama', 'hdz', 20),
        'dp': (None, 'suverenistička i tradicionalistička stranka', 'dp', 3),
        'ids': (None, 'Istra je višekulturna i višejezična regija', 'ids', 2),
        'domino': (2, 'naglaskom na jačanje nacionalnog identiteta, kulturne baštine i domoljublja', 'domino', 8),
        'hsls': (-1, 'multikulturalnom društvu HSLS se zauzima za toleranciju', 'hsls', 2)}},
    {'key': 'eu', 'topic': 'Država i svijet', 'text': 'Hrvatska treba podržavati sve tješnje povezivanje članica Europske unije.', 'short': 'Jače povezivanje EU-a', 'ches': ('eu_position', 1), 'evidence': {
        'hdz': (None, 'proeuropsku politiku temeljenu na načelima modernog hrvatskog suverenizma', 'hdz', 11),
        'most': (None, 'Most se protivi koncentriranju političke moći u rukama Europske komisije', 'most', 20),
        'dp': (None, 'DP se protivi koncentraciji političke moći u Bruxellesu', 'dp', 14),
        'ids': (None, 'stvaranje jedinstvenog europskog prostora', 'ids', 2),
        'domino': (-1, 'pojedine politike EU-a prihvaćaju samo ako su u skladu s hrvatskim interesima', 'domino', 24),
        'drito': (1, 'hrvatska vanjska politika unutar tog euroatlantskog okvira produbljuje', 'drito', 10),
        'hns': (2, 'aktivna uloga u jezgri europskih integracija', 'hns-eu', None),
        'hsu': (1, 'HSU se svrstava uz druge proeuropske stranke', 'hsu', None),
        'hss': (1, 'demokratsku Hrvatsku unutar Europske unije', 'hss', None)}},
    {'key': 'decentralizacija', 'topic': 'Država i svijet', 'text': 'Više ovlasti i novca treba prebaciti iz Zagreba na regije, gradove i općine.', 'short': 'Decentralizacija', 'ches': ('regions', -1), 'evidence': {
        'hdz': (None, 'funkcionalnu i fiskalnu decentralizaciju', 'hdz', 20),
        'ids': (None, 'IDS odbacuje svaki centralizam, uključujući i istarski', 'ids', 2),
        'dp': (None, 'Ovim mjerama bi se Hrvatska decentralizirala', 'dp', 28),
        'hns': (2, 'Fiskalna decentralizacija treba omogućiti lokalnim sredinama da zadrže veći dio prihoda', 'hns-lokalna', None),
        'hsu': (1, 'ravnomjerniji regionalni razvoj i jačanje utjecaja lokalne samouprave', 'hsu', None)}},
    {'key': 'sigurnost', 'topic': 'Država i svijet', 'text': 'Za borbu protiv kriminala potrebne su strože mjere i veće ovlasti policije, čak i uz manje građanskih sloboda.', 'short': 'Strože mjere protiv kriminala', 'ches': ('civlib_laworder', 1), 'evidence': {
        'domino': (1, 'Predlaže se povećanje broja policijskih postaja', 'domino', 22)}},
    {'key': 'vojni', 'topic': 'Država i svijet', 'text': 'Temeljno vojno osposobljavanje mladića treba biti obvezno.', 'short': 'Obvezni vojni rok', 'evidence': {
        'hdz': (2, 'Zastupnici parlamentarne većine i oporbe, osim Centra, Možemo! i GLAS-a, nisu u ponedjeljak sporili nužnost ponovnog uvođenja', 'sabor-vojni', None),
        'sdp': (1, 'podržava ponovno uvođenje temeljnog vojnog osposobljavanja', 'sabor-vojni', None),
        'mozemo': (-2, 'Protiv vojnog roka su i u Klubu Možemo!', 'sabor-vojni', None),
        'most': (2, 'Stav Mosta također je da nikada nismo ni trebali ukidati vojni rok', 'sabor-vojni', None),
        'dp': (2, 'Hrvatska je primorana uvesti obavezni vojni rok', 'dp', 11),
        'domino': (2, 'podržava obvezno služenje vojnog roka', 'domino', 20),
        'centar': (-2, 'riječ o neefikasnom i skupom modelu koji nije usklađen s vremenom u kojem živimo', 'sabor-vojni', None),
        'hss': (-2, 'neće podržati najavili su klubovi Možemo!, Centra i Nezavisne platforme Sjevera (NPS) te HSS-a, GLAS-a i DOSIP-a', 'sabor-vojni', None),
        'hsu': (2, 'ukidanje obveznog vojnog roka bila je pogrešna odluka', 'sabor-vojni', None),
        'hsls': (1, 'ulaganje u obranu nije bačen novac', 'sabor-vojni', None)}},
    {'key': 'referendum', 'topic': 'Država i svijet', 'text': 'O najvažnijim pitanjima trebaju izravno odlučivati građani, a ne izabrani političari.', 'short': 'Izravno odlučivanje građana', 'ches': ('people_v_elite', 1), 'evidence': {
        'most': (None, 'pojednostavljivanjem procedure referendumskog izjašnjavanja građana', 'most', 11),
        'hs': (2, 'izravnog utjecanja na političke prilike u državi preko instituta narodnog referenduma', 'hs', None)}},
    {'key': 'rusija', 'topic': 'Država i svijet', 'text': 'Europa treba više ulagati u obranu od Rusije umjesto da se vraća trgovini i dogovoru s njom.', 'short': 'Obrana od Rusije', 'ches': ('eu_russia', -1), 'evidence': {
        'hdz': (None, 'od prvog dana ruske agresije podržala Ukrajinu', 'hdz', 11),
        'mozemo': (None, 'Izražavamo punu solidarnost s Ukrajinom', 'mozemo', 94),
        'hns': (1, 'dosezanje i održavanje izdvajanja od 2 posto BDP-a za obranu', 'hns-obrana', None)}},
]

# Scan profiles: `idea` is our one-line summary, `self` the party's own words
# (quote, source, page), `points` what its documents stress (text, source, page).
PARTIES = [
    {'key': 'hdz', 'name': 'HDZ', 'full': 'Hrvatska demokratska zajednica', 'registry': 8, 'idea': 'Demokršćanska stranka desnog centra, proeuropska, članica Europske pučke stranke.',
     'self': ('stranka desnog centra, članica najveće europske političke obitelji, Europske pučke stranke', 'hdz', 6),
     'points': [('Porezno rasterećenje uz rast plaća i mirovina', 'hdz', 18), ('Domoljublje i vrijednosti Domovinskog rata', 'hdz', 20), ('Članstvo u EU-u i NATO-u, potpora Ukrajini', 'hdz', 11), ('Modernizacija vojske i čuvanje granica', 'hdz', 22)]},
    {'key': 'sdp', 'name': 'SDP', 'full': 'Socijaldemokratska partija Hrvatske', 'registry': 88, 'idea': 'Socijaldemokratska stranka lijevog centra: rad, socijalna sigurnost i javne usluge. Zajednički program za iduće izbore priprema s platformom Možemo!.',
     'self': ('To je zastava socijalne i demokratske republike, kao što je i naša stranka socijaldemokratska', 'sdp-2026', None),
     'points': [('Priuštivo stanovanje: 20.000 novih javnih stanova i 3.000 mjesta u studentskim domovima', 'sdp-stanovanje', None), ('Jače javno zdravstvo i kraće liste čekanja', 'sdp-okvir', None), ('Povratak proizvodnji, manje oslanjanja na turizam i rentu', 'sdp-okvir', None), ('Zakon o podrijetlu imovine i drukčije upravljanje javnim poduzećima', 'sdp-okvir', None), ('Kraće radno vrijeme i jače oporezivanje kapitala', 'sdp-2026', None), ('U Zagrebu s Možemo!: centar za otpad u Resniku i zatvaranje Jakuševca, Jarunski most, vrtići i škole', 'sdp-zagreb', None), ('Pravo na pobačaj u Ustavu', 'sdp-2022', None), ('Domoljublje kao briga za kvalitetu života svih građana', 'sdp-2026', None)],
     'note': 'Zajednički program s Možemo! još nije dovršen: objavljeni su nacrt stambene politike i osam područja pregovora. Stranica sdp.hr odbija automatski pristup pa su stavovi iz procjene stručnjaka, tih najava i izjava čelnika.'},
    {'key': 'mozemo', 'name': 'Možemo!', 'full': 'Možemo! - politička platforma', 'registry': 350, 'idea': 'Zelena ljevica: klima, javne usluge, radnička i manjinska prava.',
     'self': ('Mi smo zelena ljevica koja nudi viziju Hrvatske kao zemlje dobrog života', 'mozemo', 3),
     'points': [('Oporezivanje bogatstva i viška nekretnina', 'mozemo', 69), ('Besplatan i dostupan pobačaj, pravo u Ustavu', 'mozemo', 79), ('Obnovljiva energija i zelena industrija', 'mozemo', 10), ('Sa SDP-om: 20.000 novih javnih stanova', 'sdp-stanovanje', None), ('Solidarnost s Ukrajinom, protiv militarizacije društva', 'mozemo', 94)]},
    {'key': 'most', 'name': 'Most', 'full': 'Most', 'registry': 245, 'idea': 'Konzervativna stranka desnog centra usmjerena protiv korupcije, kritična prema središtu EU-a.',
     'self': ('otvorena stranka desnog centra', 'most', 7),
     'points': [('Protiv klijentelizma i korupcije', 'most', 3), ('Kršćanski svjetonazor, obitelj i priziv savjesti', 'most', 8), ('Rasterećenje rada i manje državnih poduzeća', 'most', 13), ('Lakši referendum, dopisno i e-glasovanje', 'most', 11)]},
    {'key': 'dp', 'name': 'DP', 'full': 'Domovinski pokret', 'registry': 362, 'idea': 'Suverenistička i tradicionalistička desnica.',
     'self': ('suverenistička i tradicionalistička stranka', 'dp', 3),
     'points': [('Zaštita života od začeća, izlazak iz Istanbulske konvencije', 'dp', 6), ('Povratak dijela ovlasti iz Bruxellesa državama', 'dp', 14), ('Niži porezi, zabrana prodaje strateških tvrtki', 'dp', 16), ('Samodostatnost u hrani, vodi i energiji', 'dp', 18)]},
    {'key': 'domino', 'name': 'DOMiNO', 'full': 'Dom i nacionalno okupljanje', 'registry': 409, 'idea': 'Nacionalno-konzervativna desnica, nastala odvajanjem iz DP-a.',
     'self': ('jačanje suvereniteta, veći utjecaj naroda na političke procese te zaštitu kulturnog identiteta Hrvatske', 'domino', 27),
     'points': [('Obitelj, demografija i tradicionalne vrijednosti', 'domino', 6), ('Stroža pravila za strane radnike i granice', 'domino', 26), ('Politike EU-a samo ako su u hrvatskom interesu', 'domino', 24), ('Obvezni vojni rok i dostupno javno zdravstvo', 'domino', 20)]},
    {'key': 'centar', 'name': 'Centar', 'full': 'Centar', 'registry': 290, 'idea': 'Progresivna liberalna stranka: niski porezi, sekularna država, reforma uprave.',
     'self': ('progresivna politička stranka koja svoje politike temelji na suvremenim europskim liberalnim načelima', 'centar-vizija', None),
     'points': [('Jedinstveni porez na dohodak i dobit od 10 %', 'centar', None), ('Manje lokalnih jedinica i ministarstava', 'centar', None), ('Sekularnost, antifašizam i osobna prava', 'centar', None), ('Izbor između HZZO-a i konkurencije', 'centar', None)]},
    {'key': 'fokus', 'name': 'Fokus', 'full': 'Fokus', 'registry': 365, 'idea': 'Ekonomski liberalna stranka centra: manje poreza, propisa i države.',
     'self': ('liberalna stranka političkog centra koja se zalaže za manje poreze i regulacije te manji i učinkovitiji javni sektor', 'fokus', None),
     'points': [('Niži porezi i manje birokracije', 'fokus-porezi', None), ('Privatna konkurencija u zdravstvu', 'fokus-zdravstvo', None)],
     'note': 'U pročitanim dokumentima nema stava o pobačaju, braku, migracijama, manjinama ni vojnom roku.'},
    {'key': 'drito', 'name': 'Drito', 'full': 'Drito', 'registry': 426, 'idea': 'Nova stranka koja naglašava antitotalitarizam, obrazovanje i zaštitu prostora.',
     'self': ('DRITO JE GLAS ZA, A NE PROTIV', 'drito', 14),
     'points': [('Protiv svih totalitarizama', 'drito', 7), ('Veća ulaganja u obrazovanje i znanost', 'drito', 11), ('Zaštita zemlje, obale i vode', 'drito', 12), ('Euroatlantska vanjska politika', 'drito', 10)],
     'note': 'U brošuri i deklaraciji nema stava o porezima, pobačaju, braku, migracijama, manjinama ni vojnom roku.'},
    {'key': 'ids', 'name': 'IDS', 'full': 'Istarski demokratski sabor', 'registry': 14, 'idea': 'Liberalna regionalna stranka Istre: decentralizacija, dvojezičnost, antifašizam.',
     'self': ('IDS odbacuje svaki centralizam, uključujući i istarski', 'ids', 2),
     'points': [('Istra kao višekulturna i višejezična regija', 'ids', 2), ('Slobodno tržište i privatno vlasništvo', 'ids', 4), ('Odvojenost države od crkve', 'ids', 6)]},
    {'key': 'sdss', 'name': 'SDSS', 'full': 'Samostalna demokratska srpska stranka', 'registry': 100, 'idea': 'Stranka srpske manjine: manjinska prava, socijalna država, regionalizam.',
     'self': ('Građanska, liberalna demokracija, koja stoji u osnovi europske i američke političke demokracije', 'sdss', 2),
     'points': [('Pravo na osigurano zdravstvo i školovanje', 'sdss', 2), ('Regionalizam i manjinska samouprava', 'sdss', 7), ('Obnova povjerenja između Hrvata i Srba', 'sdss', 4)],
     'note': 'Program na stranici stranke je iz 1997.; procjena stručnjaka je iz 2024.'},
    {'key': 'hns', 'name': 'HNS', 'full': 'Hrvatska narodna stranka - liberalni demokrati', 'registry': 45, 'idea': 'Liberalno-demokratska proeuropska stranka.',
     'self': ('hrvatska je politička stranka liberalno-demokratskog usmjerenja', 'hns', None),
     'points': [('Niži porezi i doprinosi na plaće', 'hns-gospodarstvo', None), ('Fiskalna decentralizacija', 'hns-lokalna', None), ('Uloga u jezgri EU-a', 'hns-eu', None), ('Uređeno useljavanje i integracija', 'hns-migracije', None)]},
    {'key': 'hsls', 'name': 'HSLS', 'full': 'Hrvatska socijalno-liberalna stranka', 'registry': 3, 'idea': 'Liberalna stranka centra: pojedinac, poduzetništvo, tolerancija.',
     'self': ('prosperitet društva temeljen na poduzetništvu, obrazovanju, znanosti, očuvanju okoliša, moralnoj odgovornosti i radu', 'hsls', 3),
     'points': [('Jednaka i neotuđiva prava svih ljudi', 'hsls', 1), ('Protiv nacionalne i vjerske nesnošljivosti', 'hsls', 2)],
     'note': 'Pročitana su samo opća načela stranke, bez konkretnih mjera.'},
    {'key': 'hss', 'name': 'HSS', 'full': 'Hrvatska seljačka stranka', 'registry': 9, 'idea': 'Seljačka i socijalna stranka na naslijeđu braće Radić.',
     'self': ('humanistička i socijalno osjetljiva stranka', 'hss', 1),
     'points': [('Sloga, mir, pravica i čovječnost', 'hss', 1), ('Socijalna pravda i Hrvatska unutar EU-a', 'hss', 1)],
     'note': 'Pročitan je samo statut; program na stranici stranke nije pronađen.'},
    {'key': 'hsu', 'name': 'HSU', 'full': 'Hrvatska stranka umirovljenika', 'registry': 101, 'idea': 'Interesna stranka umirovljenika, za socijalnu državu.',
     'self': ('izgradnju Hrvatske kao socijalne države', 'hsu', None),
     'points': [('Mirovine, zdravstvena zaštita i domovi za umirovljenike', 'hsu', None), ('Domaća proizvodnja i zapošljavanje', 'hsu', None)],
     'note': 'Program je pisan prije ulaska Hrvatske u EU.'},
    {'key': 'hs', 'name': 'Hrvatski suverenisti', 'full': 'Hrvatski suverenisti', 'registry': 359, 'idea': 'Suverenistička i konzervativna desnica.',
     'self': ('Promičemo vrijednosti narodnog suvereniteta i slobode obranjene u Domovinskom ratu', 'hs', None),
     'points': [('Zaštita života i obitelj kao temelj društva', 'hs', None), ('Država bez prekomjernog zaduživanja', 'hs', None), ('Izravno odlučivanje referendumom', 'hs', None)],
     'note': 'Pročitane su samo kratke smjernice; program nije pronađen.'},
]


def ches_position(variable, direction, party):
    """A CHES rating as agreement with the statement, -2 to 2."""
    if party not in CHES_PARTIES:
        return None
    x = CHES[variable][CHES_PARTIES.index(party)]
    middle, half = (4, 3) if variable == 'eu_position' else (5, 5)
    return round(direction * (x - middle) / half * 2, 2)


def positions(question):
    """{party: {value, basis, quote, source, page}} of one question."""
    out = {}
    for p in PARTIES:
        key = p['key']
        value, quote, source, page = question['evidence'].get(key, (None, None, None, None))
        rated = ches_position(*question['ches'], key) if question.get('ches') else None
        if rated is not None:
            value, basis = rated, 'ches'
        elif value is not None:
            basis = 'izvor'
        else:
            continue
        out[key] = {'value': value, 'basis': basis, 'quote': quote, 'source': source, 'page': page}
    return out


@app.route('/api/stranacki-kompas')
@static_cache
def party_compass():
    cite = lambda t: {'text': t[0], 'source': t[1], 'page': t[2]}
    return jsonify({
        'checked': CHECKED,
        'sources': {k: {'title': t, 'url': u} for k, (t, u) in SOURCES.items()},
        'parties': [{**p, 'self': cite(p['self']), 'points': [cite(x) for x in p['points']],
                     'lrecon': CHES['lrecon'][CHES_PARTIES.index(p['key'])] if p['key'] in CHES_PARTIES else None,
                     'galtan': CHES['galtan'][CHES_PARTIES.index(p['key'])] if p['key'] in CHES_PARTIES else None}
                    for p in PARTIES],
        'questions': [{'key': q['key'], 'topic': q['topic'], 'text': q['text'], 'short': q['short'],
                       'positions': positions(q)} for q in QUESTIONS],
    })
