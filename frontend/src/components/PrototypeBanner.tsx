export default function PrototypeBanner({ text }: { text: string }) {
  return (
    <div role="note" className="bg-amber-100 px-4 py-2 text-center text-sm font-medium text-amber-900">
      {text}
    </div>
  );
}
