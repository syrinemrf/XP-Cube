-- 22a - Index columnstore pour le banc d'essai SQL contre MDX (script 22).
-- Usage : sqlcmd -S localhost -E -d XP_Cube_DW -i 22a_index_columnstore.sql   (puis _x10, _x100, _x1000)
-- Ajoute un index columnstore non cluster sur les deux tables de faits : c'est la reponse habituelle de
-- SQL Server aux requetes d'agregation, donc le concurrent equitable du cube. Rien d'autre n'est modifie.
-- Le bras "SQL" du banc d'essai l'ignore (OPTION IGNORE_NONCLUSTERED_COLUMNSTORE_INDEX), le bras "SQL-CS" l'utilise.
-- Pour revenir en arriere : DROP INDEX NCCI_FactWorkforce ON dbo.FactWorkforce; DROP INDEX NCCI_FactPrediction ON dbo.FactPrediction;
SET NOCOUNT ON;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'NCCI_FactWorkforce' AND object_id = OBJECT_ID(N'dbo.FactWorkforce'))
    CREATE NONCLUSTERED COLUMNSTORE INDEX NCCI_FactWorkforce ON dbo.FactWorkforce
        (EmployeeKey, PosteKey, AncienneteKey, NiveauKey, HeuresSupKey, DeplacementKey, JeuKey, AttritionObservee);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'NCCI_FactPrediction' AND object_id = OBJECT_ID(N'dbo.FactPrediction'))
    CREATE NONCLUSTERED COLUMNSTORE INDEX NCCI_FactPrediction ON dbo.FactPrediction (EmployeeKey, ProbCalibree);
SELECT DB_NAME() AS base, i.name AS index_cree, OBJECT_NAME(i.object_id) AS table_faits FROM sys.indexes i WHERE i.name LIKE N'NCCI_Fact%';
