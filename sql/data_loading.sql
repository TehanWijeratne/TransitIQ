/* =============================================================================
   TransitIQ — post-load maintenance
   -----------------------------------------------------------------------------
   The data itself is loaded by Python (src/database/build.py) from the Phase 2
   Parquet files, not by BULK INSERT from CSV. Why?
     - Parquet keeps data types (dates, booleans, decimals); CSV would lose them.
     - Surrogate keys are assigned in one place (Python), using the same cleaned
       values as every other phase, so there's no second cleaning step in SQL.
     - The whole build (create -> schema -> load -> views -> validate) is one
       reproducible command: python -m src.database.build
   This script runs after loading. It refreshes optimizer statistics and
   rebuilds indexes, so query plans reflect the freshly loaded data.
   ============================================================================= */
USE TransitIQ;
GO
ALTER INDEX ALL ON fact.incident   REBUILD;
ALTER INDEX ALL ON fact.daily_mode REBUILD;
GO
UPDATE STATISTICS fact.incident   WITH FULLSCAN;
UPDATE STATISTICS fact.daily_mode WITH FULLSCAN;
UPDATE STATISTICS dim.[date]      WITH FULLSCAN;
UPDATE STATISTICS dim.line        WITH FULLSCAN;
UPDATE STATISTICS dim.cause       WITH FULLSCAN;
GO
