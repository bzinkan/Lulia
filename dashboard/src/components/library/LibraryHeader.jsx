import styles from './Library.module.css';

export default function LibraryHeader({ title, description, records }) {
  const rows = records.filter(([, value]) => value);

  return (
    <header className={styles.header}>
      <div className={styles.intro}>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {rows.length > 0 && (
        <dl className={styles.records}>
          {rows.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </header>
  );
}
