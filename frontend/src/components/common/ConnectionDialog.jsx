import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { useAppContext } from '../../contexts/AppContext.jsx';
import { IS_INSECURE_REMOTE } from '../../utils/config.js';
import Modal from './Modal.jsx';

export default function ConnectionDialog() {
  const { connectOpen, closeConnect, connect, sync } = useAppContext();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm({ defaultValues: { token: '' } });

  // Clear the typed token whenever the dialog closes.
  useEffect(() => {
    if (!connectOpen) reset({ token: '' });
  }, [connectOpen, reset]);

  return (
    <Modal open={connectOpen} title="Connect with an access token" onClose={closeConnect}>
      <form noValidate onSubmit={handleSubmit(({ token }) => connect(token.trim()))}>
        <label className="label" htmlFor="access-token">
          Temporary bearer token
        </label>
        <input
          id="access-token"
          type="password"
          className="field font-mono"
          autoComplete="off"
          spellCheck="false"
          aria-invalid={errors.token ? 'true' : 'false'}
          aria-describedby="token-help"
          {...register('token', {
            validate: (value) => {
              const token = value.trim();
              if (!token) return 'Enter a token.';
              if (/\s/.test(token)) return 'A token cannot contain spaces or line breaks.';
              if (/^bearer/i.test(token)) return 'Paste the token only, without the word "Bearer".';
              return true;
            },
          })}
        />
        {errors.token && (
          <p role="alert" className="mt-1 text-xs text-danger">
            {errors.token.message}
          </p>
        )}
        <p id="token-help" className="mt-2 text-xs text-muted">
          Kept in memory for this tab only and sent in the Authorization header. Reloading the page removes it. The
          token is verified only when a request uses it.
        </p>
        {IS_INSECURE_REMOTE && (
          <p className="mt-2 rounded border border-warning/50 bg-warning-soft p-2 text-xs">
            The API base URL uses plain HTTP on a remote host, so the token would be sent unencrypted.
          </p>
        )}
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" className="btn" onClick={closeConnect}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={sync.status === 'running'}>
            Connect
          </button>
        </div>
      </form>
    </Modal>
  );
}
