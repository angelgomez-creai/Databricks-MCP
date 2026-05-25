import type { Components } from "react-markdown";
import ReactMarkdown from "react-markdown";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";
import remarkGfm from "remark-gfm";

type Props = {
  content: string;
  className?: string;
};

function buildComponents(): Components {
  return {
    a({ href, children, ...props }) {
      return (
        <a href={href} target="_blank" rel="noopener noreferrer" {...props}>
          {children}
        </a>
      );
    },
    pre({ children }) {
      return <div className="md-pre">{children}</div>;
    },
    code({ className, children, ...props }) {
      const match = /language-(\w+)/.exec(className ?? "");
      const text = String(children).replace(/\n$/, "");
      const isBlock = Boolean(match) || text.includes("\n");

      if (isBlock) {
        return (
          <SyntaxHighlighter
            PreTag="div"
            language={match?.[1] ?? "text"}
            style={oneDark}
            customStyle={{
              margin: 0,
              padding: "0.75rem 1rem",
              borderRadius: "6px",
              fontSize: "0.85em",
              background: "#1a1d24",
            }}
          >
            {text}
          </SyntaxHighlighter>
        );
      }

      return (
        <code className={`md-inline-code ${className ?? ""}`.trim()} {...props}>
          {children}
        </code>
      );
    },
  };
}

const markdownComponents = buildComponents();

export function MarkdownContent({ content, className }: Props) {
  const rootClass = ["markdown", className].filter(Boolean).join(" ");

  return (
    <div className={rootClass}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
