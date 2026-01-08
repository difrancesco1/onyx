import { useState, useEffect } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { SvgChevronDown, SvgChevronRight, SvgCheck } from "@opal/icons";
import Button from "@/refresh-components/buttons/Button";
import CopyIconButton from "@/refresh-components/buttons/CopyIconButton";
import { getErrorIcon, getErrorTitle } from "./errorHelpers";
import { RetryContext } from "../interfaces";

interface ResubmitProps {
  resubmit: () => void;
  suggestedRetryAfter?: number | null;
}

export const Resubmit: React.FC<ResubmitProps> = ({
  resubmit,
  suggestedRetryAfter,
}) => {
  const [countdown, setCountdown] = useState<number | null>(
    suggestedRetryAfter ? Math.ceil(suggestedRetryAfter) : null
  );

  useEffect(() => {
    if (countdown === null || countdown <= 0) return;

    const timer = setInterval(() => {
      setCountdown((prev) => {
        if (prev === null || prev <= 1) {
          clearInterval(timer);
          return null;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, [countdown]);

  const isWaiting = countdown !== null && countdown > 0;

  return (
    <div className="flex flex-col items-center justify-center gap-y-2 mt-4">
      <p className="text-sm text-neutral-700 dark:text-neutral-300">
        {isWaiting
          ? `Rate limited. You can retry in ${countdown} seconds...`
          : "There was an error with the response."}
      </p>
      <Button onClick={resubmit} disabled={isWaiting}>
        {isWaiting ? `Wait ${countdown}s` : "Regenerate"}
      </Button>
    </div>
  );
};

interface ProgressContextProps {
  retryContext: RetryContext;
}

const ProgressContext: React.FC<ProgressContextProps> = ({ retryContext }) => {
  const hasCompletedTools = retryContext.completed_tool_calls.length > 0;
  const hasPartialAnswer = !!retryContext.partial_answer;
  const hasPartialReasoning = !!retryContext.partial_reasoning;

  if (!hasCompletedTools && !hasPartialAnswer && !hasPartialReasoning) {
    return null;
  }

  return (
    <div className="mt-2 p-3 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded text-xs">
      <div className="flex items-center gap-2 mb-2 text-blue-700 dark:text-blue-300 font-medium">
        <SvgCheck className="h-4 w-4" />
        <span>Progress saved - your retry will continue from here</span>
      </div>

      {hasCompletedTools && (
        <div className="text-blue-600 dark:text-blue-400 mb-1">
          <span className="font-medium">
            {retryContext.completed_tool_calls.length} tool
            {retryContext.completed_tool_calls.length !== 1 ? "s" : ""} completed
          </span>
          <span className="text-blue-500 dark:text-blue-500 ml-1">
            (
            {retryContext.completed_tool_calls
              .map((tc) => tc.tool_name)
              .join(", ")}
            )
          </span>
        </div>
      )}

      {hasPartialAnswer && (
        <div className="text-blue-600 dark:text-blue-400 mb-1">
          <span className="font-medium">Partial response received</span>
          <span className="text-blue-500 dark:text-blue-500 ml-1">
            ({retryContext.partial_answer!.length} characters)
          </span>
        </div>
      )}

      {hasPartialReasoning && (
        <div className="text-blue-600 dark:text-blue-400">
          <span className="font-medium">Partial reasoning available</span>
        </div>
      )}

      {retryContext.failed_during_tool && retryContext.failed_tool_name && (
        <div className="text-amber-600 dark:text-amber-400 mt-1">
          <span>
            Failed during: <strong>{retryContext.failed_tool_name}</strong>
          </span>
        </div>
      )}
    </div>
  );
};

export const ErrorBanner = ({
  error,
  errorCode,
  isRetryable = true,
  details,
  stackTrace,
  retryContext,
  resubmit,
}: {
  error: string;
  errorCode?: string;
  isRetryable?: boolean;
  details?: Record<string, any>;
  stackTrace?: string | null;
  retryContext?: RetryContext | null;
  resubmit?: () => void;
}) => {
  const [isStackTraceExpanded, setIsStackTraceExpanded] = useState(false);

  return (
    <div className="text-red-700 mt-4 text-sm my-auto">
      <Alert variant="broken">
        {getErrorIcon(errorCode)}
        <AlertTitle>{getErrorTitle(errorCode)}</AlertTitle>
        <AlertDescription className="flex flex-col gap-y-1">
          <span>{error}</span>
          {details?.model && (
            <span className="text-xs text-muted-foreground">
              Model: {details.model}
              {details.provider && ` (${details.provider})`}
            </span>
          )}
          {details?.tool_name && (
            <span className="text-xs text-muted-foreground">
              Tool: {details.tool_name}
            </span>
          )}

          {/* Show progress context if available */}
          {retryContext && <ProgressContext retryContext={retryContext} />}

          {stackTrace && (
            <div className="mt-2 border-t border-neutral-200 dark:border-neutral-700 pt-2">
              <div className="flex flex-1 items-center justify-between">
                <Button
                  tertiary
                  leftIcon={
                    isStackTraceExpanded ? SvgChevronDown : SvgChevronRight
                  }
                  onClick={() => setIsStackTraceExpanded(!isStackTraceExpanded)}
                >
                  Stack trace
                </Button>
                <CopyIconButton tertiary getCopyText={() => stackTrace} />
              </div>
              {isStackTraceExpanded && (
                <pre className="mt-2 p-3 bg-neutral-100 dark:bg-neutral-800 border border-neutral-200 dark:border-neutral-700 rounded text-xs text-neutral-700 dark:text-neutral-300 overflow-auto max-h-48 whitespace-pre-wrap font-mono">
                  {stackTrace}
                </pre>
              )}
            </div>
          )}
        </AlertDescription>
      </Alert>
      {isRetryable && resubmit && (
        <Resubmit
          resubmit={resubmit}
          suggestedRetryAfter={retryContext?.suggested_retry_after}
        />
      )}
    </div>
  );
};
