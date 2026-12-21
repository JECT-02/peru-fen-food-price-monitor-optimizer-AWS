USE PRECIOS_CANASTA;
GO
IF OBJECT_ID('dbo.nutriente_alimento') IS NULL
BEGIN
    CREATE TABLE dbo.nutriente_alimento (
        producto_id INT NOT NULL
            REFERENCES dbo.producto (producto_id),
        nutriente VARCHAR(20) NOT NULL
            CONSTRAINT ck_nutriente_nombre CHECK (nutriente IN
                ('kcal', 'proteina', 'grasa', 'carbohidrato', 'hierro',
                 'calcio', 'vitamina_a', 'vitamina_c')),
        valor_por_100g DECIMAL(10,3) NULL,
        fuente VARCHAR(200) NOT NULL,
        CONSTRAINT pk_nutriente_alimento PRIMARY KEY (producto_id, nutriente)
    );
END
GO
IF OBJECT_ID('dbo.requerimiento_diario') IS NULL
BEGIN
    CREATE TABLE dbo.requerimiento_diario (
        grupo_etario VARCHAR(60) NOT NULL,
        nutriente VARCHAR(20) NOT NULL
            CONSTRAINT ck_requerimiento_nutriente CHECK (nutriente IN
                ('kcal', 'proteina', 'grasa', 'carbohidrato', 'hierro',
                 'calcio', 'vitamina_a', 'vitamina_c')),
        cantidad_diaria DECIMAL(10,3) NOT NULL,
        unidad VARCHAR(20) NOT NULL,
        fuente VARCHAR(200) NOT NULL,
        CONSTRAINT pk_requerimiento PRIMARY KEY (grupo_etario, nutriente)
    );
END
GO
IF OBJECT_ID('dbo.factor_conversion') IS NULL
BEGIN
    CREATE TABLE dbo.factor_conversion (
        producto_id INT NOT NULL
            REFERENCES dbo.producto (producto_id),
        desperdicio DECIMAL(5,4) NOT NULL,
        rendimiento_coccion DECIMAL(5,4) NULL,
        fuente VARCHAR(200) NOT NULL,
        CONSTRAINT pk_factor_conversion PRIMARY KEY (producto_id)
    );
END
GO
IF OBJECT_ID('dbo.limite_porcion') IS NULL
BEGIN
    CREATE TABLE dbo.limite_porcion (
        producto_id INT NOT NULL
            REFERENCES dbo.producto (producto_id),
        porcion_minima_g DECIMAL(8,2) NOT NULL,
        porcion_maxima_g DECIMAL(8,2) NOT NULL,
        estado VARCHAR(20) NOT NULL
            CONSTRAINT ck_limite_estado CHECK (estado IN
                ('propuesto', 'validado_nutricion')),
        CONSTRAINT pk_limite_porcion PRIMARY KEY (producto_id)
    );
END
GO
