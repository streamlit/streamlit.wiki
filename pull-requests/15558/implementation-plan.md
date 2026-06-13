# Paste Files Into Chat Input

Issue: https://github.com/streamlit/streamlit/issues/10307

## Requirements

When `st.chat_input` has file upload enabled, a user should be able to focus the chat input, paste copied files, and have those files uploaded as if they were selected from disk.

## Existing Patterns

- `ChatInputValue` already includes `fileUploaderState`, so no protobuf or backend change is needed.
- `ChatInput` already creates a `dropHandler` that handles validation, single-file replacement, upload URL fetching, upload progress, errors, and chips.
- `ChatFileUploadButton` and the drag/drop overlay already share that handler.

## Implementation

- Add a small clipboard helper in `fileUploadUtils.ts` to extract `File` objects from `DataTransfer.files`, with a fallback to `DataTransfer.items`.
- Add an `onPaste` handler to the chat textarea that:
  - does nothing when upload is disabled or the widget is disabled,
  - ignores normal text-only paste,
  - prevents default only when files are present,
  - passes pasted files into the existing `dropHandler`.

## Tests

- Unit-test clipboard file extraction from `files` and `items`.
- Component-test that pasting a file uploads it and displays the uploaded file chip.
- Component-test that pasted files are ignored when `accept_file` is disabled.
