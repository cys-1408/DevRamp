import Database from "better-sqlite3";
import path from "path";

const DB_PATH = path.resolve(__dirname, "../../data/taskflow.db");

let _db: Database.Database | null = null;

export function getDatabase(): Database.Database {
  if (!_db) {
    _db = new Database(DB_PATH);
  }
  return _db;
}
