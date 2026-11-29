function renderInline(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**")
      ? <strong key={i}>{part.slice(2, -2)}</strong>
      : <span key={i}>{part}</span>
  );
}

export default function AssistantText({ content }: { content: string }) {
  const lines = content.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
  const blocks: { type: "p" | "list"; lines: string[] }[] = [];
  lines.forEach(line => {
    const isList = /^([-•]|\d+[.)])\s+/.test(line);
    const clean = line.replace(/^([-•]|\d+[.)])\s+/, "");
    const last = blocks[blocks.length - 1];
    if (isList && last?.type === "list") last.lines.push(clean);
    else if (isList) blocks.push({ type: "list", lines: [clean] });
    else blocks.push({ type: "p", lines: [line] });
  });
  return <div className="chat-formatted">{blocks.map((block, i) =>
    block.type === "list"
      ? <ul key={i}>{block.lines.map((line,j)=><li key={j}>{renderInline(line)}</li>)}</ul>
      : <p key={i}>{renderInline(block.lines.join(" "))}</p>
  )}</div>;
}
