# TODO

Ideje za nove stranice i proširenja. Kad je nešto gotovo, makni ga odavde (ili označi [x]).

## Podaci koji nedostaju (najvrjednije)

- [ ] **Kandidati za vijeća i skupštine 2013. i 2017.** Za 2021. i 2025. su uvezeni (`import_local_candidates`). Za 2013. i 2017. DIP-ova arhiva (`k_<vrsta>_<županija>_<grad>.pdf`) ima samo liste i nositelje. Kandidati bi se mogli naći samo u službenim glasnicima županija i gradova.
- [ ] **Sabor 2000.: izborne jedinice XI. i XII. i izabrani zastupnici.** Sada je 140 od 151 mandata, bez imena. Popis zastupnika tog saziva (`set_sabor_members --year 2000`, kao 2003./2007./2011.) popunio bi mandate i stranke na stranicama političara.
- [ ] **Kandidati na saborskim listama 2003.-2011.** Sada ih ima samo XII. jedinica. Izvor bi mogle biti Narodne novine ili PDF-ovi iz DIP-ove arhive.
- [ ] **Predsjednički 1992. i 1997. ispod državne razine.** Rezultati po županiji ili općini stavili bi ih na karte i stranice izlaznosti.

## Kvaliteta podataka

- [ ] **Vijećnici i nositelji lista 2001.-2009.** Vijećnici (2021., 2025.) su od 22. 12. 2026. odvojeni od političara (oznaka "vijećnik, mjesto"); s političarem ostaju samo ako su iste godine u istom mjestu bili kandidati za načelnika, gradonačelnika ili župana. Oko 1.050 vijećnika ima imenjaka nositelja liste iz istog mjesta (npr. Ivan Hren, Stubičke Toplice). Odluči treba li ih spojiti.
- [ ] **Osobe koje čekaju tvoju odluku**: tri para s dodanim prezimenom (Marija Brajdić Vuković, Ana-Marija Barnjak Lovrić, Ivana Ocvirek Orlić) i veza za Jozu Radoša (rođ. 1956.). Pokreni `python manage.py review_persons`, odluči, pa `--apply`.
- [ ] **Vukovarsko-srijemska 1997.** U skenu nedostaju dvije stranice (Vinkovci). Druga kopija izvješća zatvorila bi tu rupu.

## Nove mogućnosti

- [ ] **Referendumi** (1991. neovisnost, 2013. brak) kao nova vrsta izbora.
- [ ] **Prijevremeni lokalni izbori.** Sada je zabilježeno samo ponavljanje u Kraljevcu na Sutli 2021.
- [ ] **Stranica za usporedbu stranaka ili političara**, na temelju Snage stranaka i stranica političara.
- [ ] **Slike za dijeljenje po rezultatu.** `tools/build_social_images.py` već postoji.

## Aktualno

- [ ] **Potvrdi novu većinu nakon izlaska DP-a (16. 12. 2026.).** Sigurnih je 71, neodređenih šest (`SITUATION` u `webapp/sabor_now.py`). Prati: odluku Kukavice (19. 12.), povratak Šipića umjesto Mišića, izjave Dabre i Mesića, objavu popisa nove većine i glasovanje u Saboru (očekuje se 18. 1. 2027.).
- [ ] **Glasovanja iz Sabora.** Popis glasovanja po zastupniku (sabor.hr / edoc) pokazao bi tko stvarno glasuje s većinom, umjesto ručne procjene.
- [ ] **Stranački kompas: program SDP-a.** Stranica sdp.hr odbija automatski pristup. Preuzmi PDF programa iz preglednika i stavi ga u `files/`, pa se stavovi SDP-a mogu potkrijepiti citatima. Isto vrijedi za nove programe Drita i Fokusa kad izađu.
