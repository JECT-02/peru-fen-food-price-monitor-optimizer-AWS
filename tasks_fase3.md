# Tasks de la fase 3

Rama de trabajo: `f1/solver` (a crear desde `main`). Corresponde a **F1** del roadmap de `Architecture.md`: optimizador MILP en Lambda ZIP (PuLP + highspy), tolerancias, alternativas, caso infactible y tests.

Criterio de avance de F1: casos de prueba del solver pasando y revision nutricional hecha.

Nota de phase gating: el criterio de F0 (corrida de 7 dias >= 90% desde AWS) sigue pendiente de credenciales reales. El desarrollo del solver en esta fase es local y no toca AWS, por lo que puede avanzar en paralelo; su despliegue y activacion quedan condicionados al cierre de F0.

Reglas fijas que aplican (de `AGENTS.md` y `Architecture.md`): solver PuLP con HiGHS via highspy (CBC es el default de PuLP, hay que seleccionar HiGHS explicitamente), un solo objetivo por corrida (minimizar suma precio x gramos comprados), variables continuas x_i >= 0 en gramos comprados y binarias y_i con vinculo m_i*y_i <= x_i <= M_i*y_i, nutrientes MVP (kcal, proteina, grasa, carbohidrato, hierro, calcio, vitamina A, vitamina C), tolerancia nutricional 90-110% por nutriente (kcal con rango alrededor del requerimiento), diversidad minima 2 fuentes de proteina y 3 verduras via y_i, limites por alimento y por grupo, alergias como exclusiones duras, abarrote (aceite, sal, ajo, condimentos) como margen prorrateado fijo fuera del solver, perfiles (Ahorro, Balanceado, Alta proteina) cambiando pisos y no objetivos, cortes de variedad solo sobre y_i con K=3, caso infactible = segunda corrida sin tope de presupuesto reportando el costo minimo viable del dia, sin comentarios en codigo.

## A. Datos de referencia (sin inventar: solo tablas reales)

- [ ] 1. Adquirir las Tablas Peruanas de Composicion de Alimentos (CENAN/INS): composicion por 100 g de los 43 alimentos canonicos para los 8 nutrientes MVP. Origen documentado en `docs/`. Item abierto vigente: verificacion formal de la licencia de uso.
- [ ] 2. Requerimientos nutricionales por edad/sexo (Minsa/INS, con FAO/WHO/EFSA de respaldo): tablas de referencia para ninos y adultos, documentando la fuente exacta de cada valor.
- [ ] 3. Factores de desperdicio y rendimiento de coccion por alimento (catalogo del plan): convierte gramos comprados en gramos comestibles y cocidos. Fuente: tablas CENAN/INS o literatura nutricional citada; ningun factor inventado.
- [ ] 4. Limites de porcion por alimento (m_i porcion practica minima, M_i tope de palatabilidad semanal) y por grupo: valores propuestos y validados en la revision nutricional (item 12).
- [ ] 5. Cargar todo en tablas locales (`dbo.nutriente_alimento`, `dbo.requerimiento`, `dbo.factor_conversion`) con su fuente citada por fila.

## B. Solver MILP (local, sin AWS)

- [ ] 6. Instalar PuLP + highspy y verificar que HiGHS se selecciona explicitamente en el modelo.
- [ ] 7. Construir el modelo: variables x_i/y_i, vinculo de activacion, objetivo de costo minimo con precios efectivos vigentes (minimo entre tiendas por alimento canonico, de la DB local), restricciones nutricionales 90-110%, kcal con rango, diversidad por grupo, limites por alimento/grupo, exclusiones por alergia, tope de presupuesto.
- [ ] 8. Abarrote como margen prorrateado fijo fuera del solver, sumado al costo final del plan.
- [ ] 9. Perfiles Ahorro / Balanceado / Alta proteina: cambios de pisos (proteina, diversidad) con un objetivo por corrida.
- [ ] 10. Cortes de variedad: exclusion de la combinacion previa solo sobre y_i, K=3.
- [ ] 11. Caso infactible: segunda corrida sin tope de presupuesto; reporte del costo minimo viable del dia y del alimento que impide la factibilidad.

## C. Tests del solver (requisitos del plan)

- [ ] 12. Adulto 2000 kcal: canasta que cumpla los 8 nutrientes en tolerancia.
- [ ] 13. Hogar de 4 (2 adultos, 2 ninos): sumatoria de requerimientos, canasta valida.
- [ ] 14. Caso infactible: presupuesto minimo imposible -> segunda corrida y costo minimo viable reportado.
- [ ] 15. Alergias: exclusion dura verificada (sin rastro del alimento excluido).
- [ ] 16. Presupuesto minimo: reporte del plan al borde del tope.
- [ ] 17. Determinismo: misma entrada produce siempre la misma canasta (semilla/empates documentados).
- [ ] 18. Precios faltantes: el alimento se excluye y se registra; data vieja usa el ultimo precio y expone su antiguedad.

## D. Empaquetado como Lambda ZIP

- [ ] 19. Handler del optimizador: entrada JSON del plan (perfil, hogar con bucketing posterior en F3, presupuesto, alergias), salida JSON de la canasta (alimentos, gramos, costos, nutrientes).
- [ ] 20. Empaquetado ZIP con PuLP + highspy y verificacion del limite de 250 MB sin comprimir; arquitectura fijada (arm64) en build y funcion.
- [ ] 21. Verificar que el solver corre dentro del tiempo/limite de memoria de Lambda con la canasta completa de 43 alimentos.

## E. Revision nutricional y cierre

- [ ] 22. Revision nutricional de la canasta, limites y factores (gate de F1). Si no hay nutricionista disponible: revision propia contra las tablas CENAN/INS documentada como item abierto y bloqueante del cierre formal de F1.
- [ ] 23. Registrar ADRs en `Architecture.md` por las decisiones tomadas (epsilon vs pisos para perfiles, valores de m_i/M_i, tratamiento de empates).
- [ ] 24. Merge de `f1/solver` a `main` con los tests en verde y el estado de la revision nutricional documentado.

## Puntos que solo el usuario puede ejecutar o aprobar

- Gestionar el acceso a las tablas CENAN/INS y la revision con nutricionista (gate de F1).
- Aprobar el cierre de F0 (corrida de 7 dias) antes de desplegar el solver como Lambda.
