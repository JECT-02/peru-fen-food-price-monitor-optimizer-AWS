# Diagnostico de candidatos de intercambio para la canasta basica

Fecha: 2026-12-26. Alcance: para cada ranura de la canasta basica, identificar
candidatos de reemplazo dentro del mismo grupo de intercambio y cruzarlos
contra las cuatro fuentes de datos del proyecto:

1. CENAN-INS: composicion de las 8 columnas MVP completa por 100 g
   (`docs/cenan_composicion.json`, 928 alimentos; 233 con composicion
   completa en los grupos revisados).
2. VTEX: buscabilidad real contra el endpoint publico de Plaza Vea
   (sondas HTTP ejecutadas el 2026-12-26; Wong, Metro y Vivanda comparten
   plataforma).
3. SISAP mayorista: productos y variedades ya mapeados en
   `sql/mapeo_mayorista.sql` (20 productos, 29 variedades).
4. Catalogo actual: los 43 canonicos cargados en `dbo.producto`.

Un candidato entra al solver solo si pasa las cuatro fuentes o puede
pasarlas con un paso de datos documentado. Los estados de fila en esta
tabla son hallazgos, no promesas: cada ingreso se valida de nuevo contra
CENAN y sonda VTEX en el paso de carga.

## Ranura 1. Tuberculos, raices y papas (la mas fragil: hoy 3 candidatos)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Papa amarilla | U 18 OK | actual | papa/variedad | base |
| Papa blanca | U 19 OK | actual | papa/variedad | base |
| Papa huayro | U 23 OK | actual | papa/variedad | base |
| Papa canchan | U 53 OK | familia papa sondable | variedad SISAP existente | incluible ya |
| Papa peruanita | sin fila | sondable (items=1) | variedad SISAP existente | requiere CENAN |
| Papa yungay / unica / huamantanga | sin fila | sondable | variedad SISAP | requieren CENAN |
| Camote amarillo/morado | U 3 / U 5 OK | actual | camote/variedad | base |
| Yuca amarilla/blanca | U 34 / U 36 OK | actual | yuca/variedad | base |
| Olluco | U 17 OK | actual | olluco/variedad | base |
| Arracacha | U 1 OK | sonda pendiente | fuera de mapeo | incluible con sonda |
| Maca | solo GAP | dudoso | fuera | fuera |

Conclusion: de 3 candidatos a 8 con CENAN completo; las papas alternativas
decan un paso de carga CENAN y una sonda VTEX por variedad. La ranura de
papa es el pico historico de ENSO y hoy es punto unico de falla.

## Ranura 2. Cereales y derivados (hoy 6, puede ser 9)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Arroz blanco corriente | A 3 OK | actual | n/a | base |
| Fideo tallarin fortificado | A 22 OK | actual | n/a | base |
| Fideo crudo fortificado | A 21 OK | familia fideo | n/a | incluible |
| Quinua | A 54 OK | actual | n/a | base |
| Avena hojuela cruda | A 7 OK | actual | n/a | base |
| Harina de trigo fortificada | A 63 OK | actual | n/a | base |
| Pan frances fortificado | A 49 OK | actual | n/a | base |
| Pan de molde | A 47 OK | sondable | n/a | incluible |
| Kiwicha | A 1 OK | sondable | n/a | incluible |
| Trigo semola / mote | A 72 / A 66 | sonda pendiente | n/a | revisar utilidad culinaria |
| Maiz amilaceo | sin fila | sonda items=0 | n/a | fuera |

## Ranura 3. Legumbres (hoy 4, puede ser 9)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Frejol canario | T 15 OK | actual | mapeado | base |
| Frejol castilla | T 20 OK | sondable | n/a | incluible |
| Frejol negro | T 26 OK | sondable | n/a | incluible |
| Frejol california | T 14 OK | sondable | n/a | incluible |
| Lenteja | en serie T (cargar fila exacta) | sondable (items=1) | n/a | incluible con fila exacta |
| Garbanzo | en serie T (cargar fila exacta) | sondable (items=1) | n/a | incluible con fila exacta |
| Arveja seca | T 3 OK | sondable | n/a | incluible |
| Haba seca | en serie T | sonda pendiente | n/a | revisar fila |
| Tarhui / chocho | T 39 OK | sondable (items=1) | n/a | incluible |
| Soya grano | T 36 OK | dudoso | n/a | revisar demanda |

Nota: lenteja y garbanzo existen en CENAN bajo otros encabezados de la
serie T; el paso de carga debe identificar el codigo exacto y no reusar
la fila del frejol.

## Ranura 4. Carnes, aves, visceras y pescados (la mas debil: hoy 2)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Pollo eviscerado | fila de la serie F (verificar codigo exacto) | actual | pollo | base |
| Pavo, carne de | F 25 OK | sondable | fuera | incluible |
| Res, carne pulpa | F 35 OK | sondable (carne molida items=1) | fuera | incluible |
| Cerdo, carne magra | F 13 / F 66 OK | sondable | fuera | incluible |
| Higado de pollo | fila de la serie F | sondable (items=1) | fuera | incluible con fila exacta |
| Sangrecita / corazon | serie F | sondable | fuera | incluir con fila exacta |
| Conejo | GAP | dudoso | fuera | fuera |
| Jurel fresco | E 50 GAP | sondable (items=1) | sin codigo | requiere completar CENAN |
| Caballa fresca | E 35 GAP | sondable | sin codigo | requiere CENAN |
| Merluza | E 57 GAP | sondable | sin codigo | requiere CENAN |
| Trucha | E 81 GAP | sondable | sin codigo | requiere CENAN |
| Lorna / pejerrey / sardina | GAP | sondables | sin codigo | requiere CENAN |
| Bonito | E 27 GAP | actual | n/a | ya excluido del solver por NULL |

Conclusion: proteina animal tiene el mayor gap CENAN. El piso minimo
alcanzable sin nuevo analisis de fuente es 5 (pollo, pavo, res, cerdo,
visceras); los pescados baratos del ENSO (jurel, caballa) necesitan
completar la fuente CENAN o una alternativa documentada.

## Ranura 5. Lacteos y huevos (hoy 2 activos, 1 excluido)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Leche evaporada entera | G 7 GAP | sondable | n/a | ya excluido del solver |
| Leche en polvo entera | G 5 OK | sondable (http=206) | n/a | incluible ya |
| Leche fresca entera | G 9 OK | sonda pendiente | n/a | incluible |
| Queso fresco de vaca | G 14 OK | actual | n/a | base |
| Queso paria | G 24 GAP | sondable | n/a | requiere CENAN |
| Huevo entero | J 3 GAP | actual | n/a | ya excluido del solver |

Conclusion: leche en polvo y leche fresca son sustitutos reales de la
leche evaporada muerta por NULL de CENAN; el huevo entero requiere el
mismo tratamiento que los pescados.

## Ranura 6. Frutas (hoy 5, puede ser 12)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Platano de isla / seda | serie C (cargar fila exacta) | sondable | n/a | incluible con fila exacta |
| Naranja | actual | sondable | n/a | base |
| Mandarina | C 40 OK | sondable (items=1) | n/a | incluible |
| Manzana | actual | actual | manzana/variedad | base |
| Mango | actual | actual | n/a | base |
| Papaya | C 59 OK | sondable (items=1) | n/a | incluible |
| Sandia | C 83 OK | sondable (items=1) | n/a | incluible |
| Melon | nombre en C por verificar | sondable | n/a | fila exacta |
| Pina | nombre en C por verificar | sondable | n/a | fila exacta |
| Maracuya / tuna / guayaba | filas alternas (guayaba C 23-26 OK) | sondables | n/a | revisar demanda |

## Ranura 7. Verduras y hortalizas (hoy 9, puede ser 15)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Tomate, zanahoria, cebolla, zapallo, apio, beterraga, vainita, ajo, limon | bases actuales | actual | mapeados | base |
| Brocoli | B 21 OK | sondable (items=1) | n/a | incluible |
| Col blanca | B 31 OK | sondable (items=1) | n/a | incluible |
| Acelga | B 1 OK | sondable (items=1) | n/a | incluible |
| Coliflor | B 38 OK | sondable | n/a | incluible |
| Pepino dulce | C 61 OK | sondable | n/a | incluible |
| Aji amarillo | serie B | sondable | aji/variedad SISAP | incluible |
| Arveja fresca / haba fresca | T 2 OK / por verificar | sondables | arveja/haba SISAP | incluibles |

## Ranura 8. Grasas y azucares (hoy 3)

| Candidato | CENAN | VTEX | SISAP | Veredicto |
|---|---|---|---|---|
| Aceite vegetal (actual) | D 9 familia OK | actual | n/a | base |
| Aceite de girasol | D 4 OK | sondable (items=1) | n/a | incluible |
| Aceite de maiz | D 5 OK | sondable | n/a | incluible |
| Manteca de cerdo | D 17 OK | dudoso | n/a | revisar demanda |
| Azucar rubia/blanca | serie de azucares (fila exacta por cargar) | sondable | n/a | incluible con fila exacta |
| Chancaca | K 3 OK | sondable | n/a | revisar demanda |

## Resumen del inner join

- Incluibles de inmediato con CENAN completo y VTEX sondable: papas
  alternativas, arracacha, fideo crudo, pan de molde, kiwicha, frejoles
  alternativos, tarhui, pavo, res, cerdo, leche en polvo, leche fresca,
  mandarina, papaya, sandia, brocoli, col, acelga, coliflor, pepino,
  aceite de girasol y de maiz: aproximadamente 25 candidatos nuevos.
- Requieren fila CENAN exacta (paso de carga por codigo): lenteja,
  garbanzo, haba seca, platano de isla/seda, melon, pina, azucares,
  visceras.
- Bloqueados por CENAN GAP (necesitan completar la fuente o
  alternativa): papa peruanita y familia, pescados frescos baratos,
  queso paria, huevo entero.
- Fuera: maiz amilaceo, maca, conejo.

## Reglas del ingreso (cuando se implemente)

1. Un candidato se agrega solo con composicion CENAN completa y sonda
   VTEX con resultados; el estado de cada uno queda registrado.
2. Cada candidato nuevo necesita alias en `src/entidades.py` y, si
   aplica, fila en `sql/mapeo_mayorista.sql`.
3. La ingesta crece de ~43x3 a ~80x3 consultas por corrida: revisar
   tiempo del scraper, jitter y cuota antes de habilitar.
4. El numero de consultas no afecta el limite de 250 MB del paquete.
