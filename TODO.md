# TODO

Ideje za nove stranice i proširenja. Kad je nešto gotovo, makni ga odavde (ili označi [x]).

## Podaci koji nedostaju (najvrjednije)

- [ ] **Kandidati za vijeća i skupštine 2013. i 2017.** Za 2021. i 2025. su uvezeni (`import_local_candidates`). Za 2013. i 2017. DIP-ova arhiva (`k_<vrsta>_<županija>_<grad>.pdf`) ima samo liste i nositelje. Kandidati bi se mogli naći samo u službenim glasnicima županija i gradova.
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

- [ ] **Potvrdi tko čini većinu od 79.** Sigurno je 77 (nakon što je dodan Ante Babić); tri zastupnika DOMiNO-a označena su kao neodređena (`SITUATION` u `webapp/sabor_now.py`). Ažuriraj i događaje kad se nešto promijeni (npr. odluka DP-a o izlasku iz Vlade).
- [ ] **Glasovanja iz Sabora.** Popis glasovanja po zastupniku (sabor.hr / edoc) pokazao bi tko stvarno glasuje s većinom, umjesto ručne procjene.

## Održavanje

- [ ] **Skratiti CLAUDE.md.** Ima oko 190 KB i svaka sesija ga cijelog učitava. Detalje po područjima premjestiti u `docs/`, a CLAUDE.md ostaviti kao kazalo: sesije bi bile brže i jeftinije.
