"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import useSWR, { mutate } from "swr";
import * as SettingsLayouts from "@/layouts/settings-layouts";
import Text from "@/refresh-components/texts/Text";
import Button from "@/refresh-components/buttons/Button";
import { errorHandlingFetcher } from "@/lib/fetcher";
import MinimalMarkdown from "@/components/chat/MinimalMarkdown";
import { SvgRefreshCw, SvgExternalLink, SvgBookOpen } from "@opal/icons";
import { cn } from "@/lib/utils";
import { usePopup } from "@/components/admin/connectors/Popup";

// Memoized outside component to prevent re-renders causing image refetch
const markdownComponents = {
  // Custom image rendering with lazy loading and styling
  img: ({ src, alt, ...props }: any) => (
    <img
      src={src}
      alt={alt || ""}
      loading="lazy"
      className="rounded-lg max-w-full my-4 shadow-md"
      {...props}
    />
  ),
  // Style h2 headers (version headers)
  h2: ({ children, ...props }: any) => (
    <h2
      className="text-2xl font-bold mt-8 mb-4 pt-6 border-t border-divider-02 first:border-t-0 first:pt-0 first:mt-0"
      {...props}
    >
      {children}
    </h2>
  ),
  // Style h3 headers (section headers)
  h3: ({ children, ...props }: any) => (
    <h3 className="text-xl font-semibold mt-6 mb-3" {...props}>
      {children}
    </h3>
  ),
};

interface ReleaseNotesData {
  content: string;
  latest_version: string | null;
  fetched_at: string;
  cooldown_remaining: number;
}

interface ReleaseNotesRefreshResponse {
  success: boolean;
  message: string;
  cooldown_remaining: number;
}

export default function ReleaseNotesPage() {
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);
  const cooldownInitialized = useRef(false);
  const { popup, setPopup } = usePopup();

  const { data, error, isLoading } = useSWR<ReleaseNotesData>(
    "/api/release-notes",
    errorHandlingFetcher,
    {
      revalidateOnFocus: false,
      revalidateOnReconnect: false,
      dedupingInterval: 60000, // Prevent re-fetching for 60 seconds
    }
  );
  const { data: versionData } = useSWR<{ backend_version: string }>(
    "/api/version",
    errorHandlingFetcher,
    {
      revalidateOnFocus: false,
      revalidateOnReconnect: false,
    }
  );

  // Check if app version is older than changelog version
  // Strip "-cloud.X" suffix but keep "-beta.X" (e.g., "v1.2.0-cloud.4" -> "v1.2.0")
  const getBaseVersion = (version: string) =>
    version.replace(/-cloud\.\d+$/, "");

  // Validate version format: vX.Y.Z with optional -suffix.N
  const isValidVersionFormat = (version: string): boolean => {
    return /^v\d+\.\d+\.\d+(-[\w]+(\.\d+)?)?$/.test(version);
  };

  // Compare versions: returns true if v1 < v2
  const isVersionOlder = (v1: string, v2: string): boolean => {
    const parse = (v: string) => {
      const base = getBaseVersion(v).replace(/^v/, "");
      const [main, suffix] = base.split("-");
      const parts = main?.split(".").map(Number) || [];
      return { parts, suffix };
    };
    const a = parse(v1);
    const b = parse(v2);

    // Compare major.minor.patch
    for (let i = 0; i < Math.max(a.parts.length, b.parts.length); i++) {
      const aPart = a.parts[i] || 0;
      const bPart = b.parts[i] || 0;
      if (aPart < bPart) return true;
      if (aPart > bPart) return false;
    }

    // Same base version - beta is older than stable
    if (a.suffix && !b.suffix) return true; // v1.2.0-beta.1 < v1.2.0
    if (!a.suffix && b.suffix) return false; // v1.2.0 > v1.2.0-beta.1

    return false; // Equal versions
  };

  const appVersion = versionData?.backend_version;
  const changelogVersion = data?.latest_version;
  // Only show version mismatch if both versions are in valid format
  const isVersionMismatch =
    appVersion &&
    changelogVersion &&
    isValidVersionFormat(appVersion) &&
    isValidVersionFormat(changelogVersion) &&
    isVersionOlder(appVersion, changelogVersion);

  // Initialize cooldown from server response on first load only
  useEffect(() => {
    if (
      !cooldownInitialized.current &&
      data?.cooldown_remaining &&
      data.cooldown_remaining > 0
    ) {
      cooldownInitialized.current = true;
      setCooldownSeconds(data.cooldown_remaining);
    }
  }, [data?.cooldown_remaining]);

  // Countdown timer for cooldown
  useEffect(() => {
    if (cooldownSeconds <= 0) return;

    const interval = setInterval(() => {
      setCooldownSeconds((prev) => {
        if (prev <= 1) {
          clearInterval(interval);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(interval);
  }, [cooldownSeconds]);

  const handleRefresh = useCallback(async () => {
    if (cooldownSeconds > 0 || isRefreshing) return;

    setIsRefreshing(true);

    try {
      const response = await fetch("/api/release-notes/refresh", {
        method: "POST",
      });
      const result: ReleaseNotesRefreshResponse = await response.json();

      setPopup({
        message: result.message,
        type: result.success ? "success" : "error",
      });
      setCooldownSeconds(result.cooldown_remaining);

      if (result.success) {
        // Revalidate the release notes data
        mutate("/api/release-notes");
        // Also clear notification state
        mutate("/api/release-notes/has-new");
      }
    } catch (e) {
      setPopup({
        message: "Failed to refresh release notes",
        type: "error",
      });
    } finally {
      setIsRefreshing(false);
    }
  }, [cooldownSeconds, isRefreshing, setPopup]);

  const formatLastUpdated = (dateStr: string) => {
    const date = new Date(dateStr);
    return date.toLocaleDateString(undefined, {
      year: "numeric",
      month: "long",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  return (
    <SettingsLayouts.Root>
      <SettingsLayouts.Header
        icon={SvgBookOpen}
        title="Release Notes"
        description={
          data ? (
            <Text as="p" secondaryBody text03>
              Last updated: {formatLastUpdated(data.fetched_at)}
            </Text>
          ) : undefined
        }
        rightChildren={
          <div className="flex flex-row gap-2 items-center">
            <Button
              leftIcon={SvgRefreshCw}
              tertiary
              onClick={handleRefresh}
              disabled={cooldownSeconds > 0 || isRefreshing}
            >
              {cooldownSeconds > 0
                ? `Wait ${cooldownSeconds}s`
                : isRefreshing
                  ? "Refreshing..."
                  : "Refresh"}
            </Button>
            <Button
              leftIcon={SvgExternalLink}
              tertiary
              onClick={() =>
                window.open("https://docs.onyx.app/changelog", "_blank")
              }
            >
              View on Docs
            </Button>
          </div>
        }
      />

      <SettingsLayouts.Body>
        {popup}
        {isLoading ? (
          <div className="flex justify-center items-center py-12">
            <Text as="p" text03>
              Loading release notes...
            </Text>
          </div>
        ) : error ? (
          <div className="flex flex-col gap-4 items-center py-12">
            <Text as="p" text03>
              Unable to load release notes.
            </Text>
            <Button
              onClick={() =>
                window.open("https://docs.onyx.app/changelog", "_blank")
              }
              leftIcon={SvgExternalLink}
            >
              View release notes at https://docs.onyx.app/changelog
            </Button>
          </div>
        ) : null}

        {isVersionMismatch && (
          <div className="p-3 rounded-lg bg-background-warning-subtle border border-border-warning mb-4">
            <Text as="p" secondaryBody>
              Your app is running <strong>{appVersion}</strong>, but the latest
              version is <strong>{changelogVersion}</strong>. You won't have the
              latest features and improvements until you update!
            </Text>
          </div>
        )}

        {data && (
          <div className="changelog-content">
            <MinimalMarkdown
              content={data.content}
              className="prose-lg"
              components={markdownComponents}
            />
          </div>
        )}
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}
