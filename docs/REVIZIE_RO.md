# Ce schimbă noua versiune

Articolul este concentrat pe auditarea provenienței predicțiilor. Detectorul
slab rămâne un studiu de caz documentat; valorile sale nu au fost cosmetizate.
Modelele originale nu au fost reantrenate pentru această revizie.

Observațiile recenziei sunt tratate prin schimbări verificabile:

- **Contribuție prea largă:** selecția de arhitectură, simularea FedAvg și
  discuția TNM sunt retrase din demonstrația principală. Implementările lor
  istorice rămân disponibile în cod.
- **Validare semantică doar funcțională:** noua evaluare introduce incidente
  controlate, inclusiv evenimente pierdute, calibrări din altă rulare,
  inconsistențe ale scorului/flagului, octeți modificați și afirmații
  contradictorii despre partiții. Rezultatele se citesc ca acoperire a
  contractului, nu ca rată de detecție a incidentelor clinice reale.
- **Comparație cu loguri:** sunt evaluate atât verificări locale ale
  înregistrărilor JSONL, cât și o implementare JSON care primește aceleași
  dovezi ca implementarea RDF. Metadatele suplimentare nu sunt atribuite
  formatului RDF ca avantaj intrinsec.
- **Limite insuficient demonstrate:** o rescriere coerentă a predicției și a
  dovezilor ei verifică explicit ce rămâne invizibil fără autentificare sau
  replay. Separat, sunt numărate predicțiile greșite care trec auditul deoarece
  sunt înregistrate consecvent.
- **Poziționare față de literatură:** lucrările despre MLflow2PROV, ML
  Metadata, CWLProv, RO-Crate și screeningul pipeline-urilor delimitează
  contribuția concretă a acestui studiu.

Textul a fost rescris în jurul întrebării de cercetare, al incidentelor și al
dovezilor. Rezultatele și limitele sunt exprimate direct. Nu s-a măsurat și
nu se garantează un scor obținut de la un detector automat de text AI.

Sursele secțiunilor sunt separate, iar figurile sunt realizate în
TikZ/PGFPlots. Arhiva Overleaf conține datele grafice și tabelele necesare
compilării. Arhiva GitHub include și implementarea, rezultatele brute ale
auditului și exemple care pot fi verificate din nou.
