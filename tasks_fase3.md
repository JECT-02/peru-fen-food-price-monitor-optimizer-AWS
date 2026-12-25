# Tasks de la fase 3

Rama de trabajo: `f1/solver` (a crear desde `main`). Corresponde a **F1** del roadmap de `Architecture.md`: optimizador MILP en Lambda ZIP (PuLP + highspy), tolerancias, alternativas, caso infactible y tests.

Criterio de avance de F1: casos de prueba del solver pasando y revision nutricional hecha.

Nota de phase gating: el criterio de F0 (corrida de 7 dias >= 90% desde AWS) sigue pendiente de credenciales reales. El desarrollo del solver en esta fase es local y no toca AWS, por lo que puede avanzar en paralelo; su despliegue y activacion quedan condicionados al cierre de F0.

Reglas fijas que aplican (de `AGENTS.md` y `Architecture.md`): solver PuLP con HiGHS via highspy (CBC es el default de PuLP, hay que seleccionar HiGHS explicitamente), un solo objetivo por corrida (minimizar suma precio x gramos comprados), variables continuas x_i >= 0 en gramos comprados y binarias y_i con vinculo m_i*y_i <= x_i <= M_i*y_i, nutrientes MVP (kcal, proteina, grasa, carbohidrato, hierro, calcio, vitamina A, vitamina C), tolerancia nutricional 90-110% por nutriente (kcal con rango alrededor del requerimiento), diversidad minima 2 fuentes de proteina y 3 verduras via y_i, limites por alimento y por grupo, alergias como exclusiones duras, abarrote (aceite, sal, ajo, condimentos) como margen prorrateado fijo fuera del solver, perfiles (Ahorro, Balanceado, Alta proteina) cambiando pisos y no objetivos, cortes de variedad solo sobre y_i con K=3, caso infactible = segunda corrida sin tope de presupuesto reportando el costo minimo viable del dia, sin comentarios en codigo.

## A. Datos de referencia (sin inventar: solo tablas reales)

- [x] 1. Adquirir las Tablas Peruanas de Composicion de Alimentos (CENAN/INS): PDF 10ma edicion 2017 descargado del repositorio del INS (`docs/fuente_cenan_2017.pdf`, 3.6 MB), texto extraido (`docs/cenan_2017_texto.txt`) y parser de tablas (`scripts/extraer_cenan.py`): 928 alimentos parseados, 519 con los 8 nutrientes completos. Verificacion de licencia en `docs/fuentes_legal.md` (uso con citacion; redistribucion formal pendiente, no bloquea).
- [x] 2. Requerimientos nutricionales por edad/sexo: fuente oficial INS (Informe Tecnico "Requerimiento de energia para la poblacion peruana" 2013/2015, via alimentacionsaludable.ins.gob.pe). Cargados en `dbo.requerimiento_diario` (32 filas: 4 grupos etarios x 8 nutrientes): energia por grupo urbano/actividad ligera, hierro con biodisponibilidad moderada 10%, calcio, vitamina A y C. Proteina: FAO/WHO/UNU 2007 nivel seguro 0.83 g/kg/d adultos (pesos de referencia Minsa 59.7/50.8 kg) y 0.95 g/kg/d ninos (24.2/19.1 kg). Grasa/carbohidrato: 25% y 55% de la energia (punto medio de los rangos Minsa 20-35% / 45-65%), estado propuesto pendiente de validacion nutricional.
- [x] 3. Factores de desperdicio y rendimiento de coccion: TAFERA 2016 (INS) descargado y parseado. Factores cocido-a-crudo cargados para 29 alimentos (sancochado; arroz 0.51, frejol canario 0.51, espinaca 2.74, papas ~1.02-1.03, huevo 1.04, pollo eviscerado = entero sin menudencia 1.25, etc.) con 13 clasificados consumo directo y 1 pendiente (bonito, ausente en TAFERA). `dbo.factor_conversion`: 42 filas. PENDIENTE: desperdicio (% parte comestible) — la tabla de medidas caseras esta parseada (`docs/tafera_medidas_parseado.md`) pero el parseo por paginas pierde bloques; el smoke test usa desperdicio 0 documentado.
- [ ] 4. Limites de porcion por alimento: PENDIENTE (la fuente de porciones recomendadas del INS esta identificada en alimentacionsaludable.ins.gob.pe; valores propuestos a documentar y validar con nutricionista; el smoke test usa m=50 g y M=3500 g con escala de hogar).
- [x] 5. Datos cargados en la DB: 344 filas en `dbo.nutriente_alimento` (43 alimentos x 8 nutrientes), fuente CENAN-INS 2017 citada por fila, 7 valores ausentes en la fuente guardados como NULL (Espinaca calcio/vitC, Bonito carb/vitA, Huevos vitC, Leche evaporada hierro). Cargador: `scripts/cargar_datos_nutricionales.py` con mapeo documentado (incluye equivalencias: pollo eviscerado = carne pulpa, cafe = infusion, arroz/fideos/pan/harina = versiones fortificadas con hierro).

## B. Solver MILP (local, sin AWS)

- [x] 6. Instalar PuLP + highspy y verificar que HiGHS se selecciona explicitamente en el modelo. Versiones fijadas: pulp==3.3.2, highspy==1.11.0 (la 1.16.1 no tiene wheel arm64 para Lambda).
- [x] 7. Construir el modelo: variables x_i/y_i, vinculo de activacion, objetivo de costo minimo con precios efectivos vigentes (minimo entre tiendas por alimento canonico, de la DB local), restricciones nutricionales 90-110%, kcal con rango, diversidad por grupo, limites por alimento/grupo, exclusiones por alergia, tope de presupuesto. Implementado en `src/solver.py`; los topes de porcion escalan por `escala_hogar` (hallazgo de tests: sin escalar, un hogar de 4 era infactible).
- [x] 8. Abarrote como margen prorrateado fijo fuera del solver, sumado al costo final del plan (parametro `margen_abarrote`).
- [x] 9. Perfiles Ahorro / Balanceado / Alta proteina: piso de proteina 90% / 100% / 110% del requerimiento y 2-3 fuentes de proteina; un objetivo por corrida.
- [x] 10. Cortes de variedad: exclusion de la combinacion previa solo sobre y_i, K=3 (parametro `cortes_variedad`).
- [x] 11. Caso infactible: segunda corrida sin tope de presupuesto; estado `optimo_sin_presupuesto` y el costo de esa corrida es el minimo viable del dia.

## C. Tests del solver (requisitos del plan)

- [x] 12. Adulto 2000 kcal: canasta que cumpla los 8 nutrientes en tolerancia (`tests/test_solver.py`, datos sinteticos de prueba, no nutricionales).
- [x] 13. Hogar de 4: sumatoria de requerimientos con escala de hogar, canasta valida.
- [x] 14. Caso infactible: presupuesto minimo imposible -> segunda corrida y costo minimo viable reportado.
- [x] 15. Alergias: exclusion dura verificada (sin rastro del alimento excluido).
- [x] 16. Presupuesto minimo: plan al borde del tope verificado.
- [x] 17. Determinismo: misma entrada produce siempre la misma canasta.
- [x] 18. Precios faltantes y data vieja: verificado con la cadena local real (`scripts/prueba_solver_real.py`, rama `f1/verificacion-real`): precios vigentes al 2026-12-20, 34 alimentos utilizables, 9 excluidos con motivo (sin precio vigente o composicion incompleta), exclusiones registradas en la salida del plan.

## D. Empaquetado como Lambda ZIP

- [x] 19. Handler del optimizador: entrada y salida JSON (`src/optimizador_lambda.py`); en F2/F3 el catalogo nutricional llega de DynamoDB, hoy via el evento.
- [x] 20. Empaquetado ZIP con wheels arm64 (`scripts/build_zips.py`): optimizador.zip 98.1 MB sin comprimir (limite 250 MB), pulp==3.3.2 + highspy==1.11.0.
- [x] 21. Verificar que el solver corre dentro del tiempo/limite de memoria con la canasta completa: verificacion local con catalogo real y precios reales (`scripts/prueba_solver_real.py`): los 8 objetivos resuelven en menos de 0.15 s cada uno con 34 alimentos (limite Lambda 512 MB es holgado); la medicion dentro de Lambda queda para la ventana de despliegue.

## E. Revision nutricional y cierre

- [ ] 22. Revision nutricional de la canasta, limites y factores (gate de F1). Si no hay nutricionista disponible: revision propia contra las tablas CENAN/INS documentada como item abierto y bloqueante del cierre formal de F1.
- [ ] 23. Registrar ADRs en `Architecture.md` por las decisiones tomadas (epsilon vs pisos para perfiles, valores de m_i/M_i, tratamiento de empates).
- [ ] 24. Merge de `f1/solver` a `main` con los tests en verde y el estado de la revision nutricional documentado.

## Puntos que solo el usuario puede ejecutar o aprobar

- Gestionar el acceso a las tablas CENAN/INS y la revision con nutricionista (gate de F1).
- Aprobar el cierre de F0 (corrida de 7 dias) antes de desplegar el solver como Lambda.
