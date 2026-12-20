USE PRECIOS_CANASTA;
GO
IF OBJECT_ID('dbo.precio_mayorista') IS NULL
BEGIN
    CREATE TABLE dbo.precio_mayorista (
        precio_mayorista_id BIGINT IDENTITY(1,1) PRIMARY KEY,
        consulta_id BIGINT NOT NULL
            REFERENCES dbo.consulta_bronze (consulta_id),
        codigo_sisap VARCHAR(10) NULL,
        producto_sisap NVARCHAR(120) NOT NULL,
        variedad NVARCHAR(120) NULL,
        mercado VARCHAR(30) NOT NULL,
        fecha_dato DATE NOT NULL,
        precio_min DECIMAL(10,2) NULL,
        precio_prom DECIMAL(10,2) NULL,
        precio_max DECIMAL(10,2) NULL,
        unidad_base VARCHAR(60) NULL
    );
END
GO
IF NOT EXISTS
(
    SELECT 1 FROM sys.indexes
    WHERE name = 'ix_mayorista_fecha'
      AND object_id = OBJECT_ID('dbo.precio_mayorista')
)
BEGIN
    CREATE INDEX ix_mayorista_fecha
        ON dbo.precio_mayorista (mercado, fecha_dato DESC);
END
GO
