/** Global Modal Renderer - Renders modals based on activeModal state */

import { useActiveModal, useModalActions } from '@store/appStore';
import { CreateAccountModal } from './CreateAccountModal';

export function ModalRenderer() {
  const activeModal = useActiveModal();
  const { closeModal } = useModalActions();

  // Close modal on Escape key
  // Note: We don't strictly need this here since the modal components handle their own close,
  // but it's good to have a global handler as backup

  if (!activeModal) return null;

  // Render the appropriate modal based on activeModal ID
  switch (activeModal) {
    case 'create-account':
      return <CreateAccountModal />;

    // Add more modal cases here as needed
    // case 'settings':
    //   return <SettingsModal />;

    default:
      console.warn(`Unknown modal: ${activeModal}`);
      // Close unknown modals to prevent stuck state
      closeModal();
      return null;
  }
}