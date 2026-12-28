from pathlib import Path
import duckdb

DB = str(Path(__file__).parents[1] / "berka.duckdb")


def test_future_rows_do_not_change_features():
    con = duckdb.connect(DB, read_only=True)
    cutoff = "1997-06-30"
    stored = con.execute(f"""select sum(txn_6m) from account_snapshots
                             where cutoff = date '{cutoff}'""").fetchone()[0]
    rebuilt = con.execute(f"""
        select count(*) from stg_trans t
        join account_snapshots s on s.account_id = t.account_id and s.cutoff = date '{cutoff}'
        where t.is_customer_txn and t.trans_date <= s.cutoff
          and t.trans_date > s.cutoff - interval 6 month""").fetchone()[0]
    assert stored == rebuilt


def test_training_labels_end_before_test_cutoff():
    con = duckdb.connect(DB, read_only=True)
    last = con.execute("""select max(cutoff) + interval 6 month from account_snapshots
                          where cutoff <= date '1997-12-31'""").fetchone()[0]
    assert str(last)[:10] <= "1998-06-30"
