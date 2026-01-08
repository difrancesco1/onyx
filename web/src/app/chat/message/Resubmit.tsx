import { useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { SvgChevronDown, SvgChevronRight, SvgCheckCircle } from "@opal/icons";
import Button from "@/refresh-components/buttons/Button";
import CopyIconButton from "@/refresh-components/buttons/CopyIconButton";
import { getErrorIcon, getErrorTitle } from "./errorHelpers";

interface ResubmitProps {
  resubmit: () => void;
}

export const Resubmit: React.FC<ResubmitProps> = ({ resubmit }) => {
  return (
    <div className="flex flex-col items-center justify-center gap-y-2 mt-4">
      <p className="text-sm text-neutral-700 dark:text-neutral-300">
        There was an error with the response.
      </p>
      <Button onClick={resubmit}>Regenerate</Button>
    </div>
  );
};

interface PartialStateInfoProps {
  partialAnswer?: string | null;
  completedToolCallCount?: number;
}

const PartialStateInfo: React.FC<PartialStateInfoProps> = ({
  partialAnswer,
  completedToolCallCount,
}) => {
  const [isExpanded, setIsExpanded] = useState(false);
  const hasPartialAnswer = partialAnswer && partialAnswer.trim().length > 0;
  const hasToolCalls = completedToolCallCount && completedToolCallCount > 0;

  if (!hasPartialAnswer && !hasToolCalls) {
    return null;
  }

  return (
    <div className="mt-3 p-3 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-md">
      <div className="flex items-center gap-2 text-green-700 dark:text-green-400">
        <SvgCheckCircle className="w-4 h-4" />
        <span className="text-sm font-medium">Partial progress saved</span>
      </div>
      <div className="mt-2 text-xs text-green-600 dark:text-green-500">
        {hasToolCalls && (
          <p>
            {completedToolCallCount} tool call
            {completedToolCallCount > 1 ? "s" : ""} completed
          </p>
        )}
        {hasPartialAnswer && (
          <div className="mt-1">
            <Button
              tertiary
              leftIcon={isExpanded ? SvgChevronDown : SvgChevronRight}
              onClick={() => setIsExpanded(!isExpanded)}
              className="text-green-600 dark:text-green-500 p-0 h-auto"
            >
              {isExpanded ? "Hide" : "Show"} partial response
            </Button>
            {isExpanded && (
              <div className="mt-2 p-2 bg-white dark:bg-neutral-800 border border-green-200 dark:border-green-800 rounded text-neutral-700 dark:text-neutral-300 max-h-32 overflow-auto">
                {partialAnswer.length > 500
                  ? partialAnswer.substring(0, 500) + "..."
                  : partialAnswer}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export const ErrorBanner = ({
  error,
  errorCode,
  isRetryable = true,
  details,
  stackTrace,
  resubmit,
  partialAnswer,
  completedToolCallCount,
  hasPartialState,
}: {
  error: string;
  errorCode?: string;
  isRetryable?: boolean;
  details?: Record<string, any>;
  stackTrace?: string | null;
  resubmit?: () => void;
  partialAnswer?: string | null;
  completedToolCallCount?: number;
  hasPartialState?: boolean;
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
          {hasPartialState && (
            <PartialStateInfo
              partialAnswer={partialAnswer}
              completedToolCallCount={completedToolCallCount}
            />
          )}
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
      {isRetryable && resubmit && <Resubmit resubmit={resubmit} />}
    </div>
  );
};
