# TODO

Ideje za nove stranice i proširenja. Kad je nešto gotovo, makni ga odavde (ili označi [x]).

## Analitika

- [ ] **Izbori bez protukandidata** (nova stranica u Analitici)
  - Što već postoji: Početna ima slider "Sve više izbora bez protukandidata" (broj utrka s jednim kandidatom po godini, 17 u 2009. → 119 u 2025.), Ponovni izbor i Lokalni označavaju "jedini kandidat".
  - Što nedostaje: vlastita stranica za načelnike, gradonačelnike i župane od 2009. do 2025.
    - broj i udio takvih utrka po godini i vrsti (općina / grad / županija);
    - karta općina koje su imale samo jednog kandidata, po godini ili zbirno;
    - popis mjesta i kandidata, s brojem puta koliko je netko pobijedio bez protukandidata;
    - po strankama: čiji su kandidati najčešće bili sami;
    - izlaznost u takvim utrkama u odnosu na one s više kandidata;
    - isto za vijeća i izborne jedinice 1993./1997., gdje su podaci potpuni.

- [ ] **Ponovni izbor istog kandidata** (proširenje postojeće stranice)
  - Što već postoji: stranica Ponovni izbor (`/ponovni-izbor`) za načelnike, gradonačelnike i župane 2009.-2025. Prikazuje tko je ponovno izabran, tko je izgubio, tko se nije kandidirao, tko je pobijedio na svim izborima, tijesne pobjede, županije i kartu općina.
  - Moguća proširenja:
    - Sabor: koliko je zastupnika iz jednog saziva ponovno izabrano u sljedećem, po strankama i izbornim jedinicama;
    - Europski parlament: ponovno izabrani zastupnici;
    - spoj s "bez protukandidata": koliko je ponovnih izbora bilo bez ikakvog protukandidata.

## Podaci koji nedostaju (najvrjednije)

- [ ] **Kandidati na listama za vijeća i skupštine 2013.-2025.** Sada su spremljene samo liste. Ako DIP-ove datoteke imaju kandidate, tisuće lokalnih političara ušle bi u pretragu, Prelaske, Žene u politici i Najvjernije. Vjerojatno najveći pojedinačni dobitak.
- [ ] **Sabor 2000.: izborne jedinice XI. i XII. i izabrani zastupnici.** Sada je 140 od 151 mandata, bez imena. Popis zastupnika tog saziva (`set_sabor_members --year 2000`, kao 2003./2007./2011.) popunio bi mandate i stranke na stranicama političara.
- [ ] **Kandidati na saborskim listama 2003.-2011.** Sada ih ima samo XII. jedinica. Izvor bi mogle biti Narodne novine ili PDF-ovi iz DIP-ove arhive.
- [ ] **Predsjednički 1992. i 1997. ispod državne razine.** Rezultati po županiji ili općini stavili bi ih na karte i stranice izlaznosti.

## Kvaliteta podataka

- [ ] **Osobe koje čekaju tvoju odluku**: tri para s dodanim prezimenom (Marija Brajdić Vuković, Ana-Marija Barnjak Lovrić, Ivana Ocvirek Orlić) i veza za Jozu Radoša (rođ. 1956.). Pokreni `python manage.py review_persons`, odluči, pa `--apply`.
- [ ] **Vukovarsko-srijemska 1997.** U skenu nedostaju dvije stranice (Vinkovci). Druga kopija izvješća zatvorila bi tu rupu.

## Nove mogućnosti

- [ ] **Referendumi** (1991. neovisnost, 2013. brak) kao nova vrsta izbora.
- [ ] **Prijevremeni lokalni izbori.** Sada je zabilježeno samo ponavljanje u Kraljevcu na Sutli 2021.
- [ ] **Stranica za usporedbu stranaka ili političara**, na temelju Snage stranaka i stranica političara.
- [ ] **Slike za dijeljenje po rezultatu.** `tools/build_social_images.py` već postoji.

## Aktualno

- [ ] **Potvrdi tko čini većinu od 79.** Iz klubova je sigurno 76; tri zastupnika DOMiNO-a označena su kao neodređena (`SITUATION` u `webapp/sabor_now.py`). Ažuriraj i događaje kad se nešto promijeni (npr. odluka DP-a o izlasku iz Vlade).
- [ ] **Glasovanja iz Sabora.** Popis glasovanja po zastupniku (sabor.hr / edoc) pokazao bi tko stvarno glasuje s većinom, umjesto ručne procjene.

## Održavanje

- [ ] **Skratiti CLAUDE.md.** Ima oko 190 KB i svaka sesija ga cijelog učitava. Detalje po područjima premjestiti u `docs/`, a CLAUDE.md ostaviti kao kazalo: sesije bi bile brže i jeftinije.
