// One kind of attached thing in a confirm-delete window: what will happen to it, and each one by name.
export default function AttachedList({ heading, names }: { heading: string; names: string[] }) {
  if (names.length === 0) return null;
  return (
    <div className="rounded-lg border border-white/10 px-3 py-2">
      <p className="text-xs font-semibold text-gray-200">
        {heading} ({names.length})
      </p>
      <ul className="mt-1 max-h-28 list-disc overflow-y-auto pl-5 text-xs text-gray-400">
        {names.map(function (name, index) {
          // Two tasks can share a title, so the position in the list is part of the key.
          return <li key={index + name}>{name}</li>;
        })}
      </ul>
    </div>
  );
}
