import styles from "../styles/Chat.module.css";

export default function ChatBubble({ role, content }) {
  return (
    <div
      className={`${styles.bubble} ${
        role === "user" ? styles.userBubble : styles.botBubble
      }`}
    >
      {content}
    </div>
  );
}
