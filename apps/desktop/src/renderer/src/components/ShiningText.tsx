interface ShiningTextProps {
  text: string;
}

export function ShiningText({ text }: ShiningTextProps) {
  return (
    <span className="shining-text" title={text}>
      {text}
    </span>
  );
}
