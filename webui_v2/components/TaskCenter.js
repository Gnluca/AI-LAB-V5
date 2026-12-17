// Il Task Center precedente mostrava una coda statica e chiamava endpoint fuori
// dall’inventario V7. La relativa UI è stata rimossa: non esiste un endpoint task
// nell’AI-LAB-API.md allegato. File mantenuto per compatibilità con import legacy.
export async function initializeTaskCenter() {
  return false;
}
export function startTaskCenter() {
  return false;
}
