/**
 * Topic Drift Detection Module
 * 
 * Detects when a topic's discussion has drifted from its title and
 * suggests better titles. Designed for cost-efficiency with client-side
 * heuristics before calling the backend.
 */

import $ from "jquery";

import render_topic_drift_banner from "../templates/compose_banner/topic_drift_banner.hbs";

import * as channel from "./channel.ts";
import * as compose_banner from "./compose_banner.ts";
import * as message_edit from "./message_edit.ts";

// Client-side heuristics to minimize API calls
const CHECK_PROBABILITY = 0.3;     // Only check 30% of eligible messages
const COOLDOWN_MS = 5 * 60 * 1000; // 5 minute cooldown between checks per topic

// //for testing
// const CHECK_PROBABILITY = 1;     
// const COOLDOWN_MS = 10; 

// Track recent drift checks to avoid spamming
const recent_checks: Map<string, number> = new Map();

// Track dismissed suggestions to not re-suggest
const dismissed_suggestions: Map<string, string> = new Map();

interface TopicDriftResponse {
    checked: boolean;
    has_drift: boolean;
    confidence?: number;
    suggested_title?: string | null;
    reason?: string;
}

function get_topic_key(stream_id: number, topic: string): string {
    return `${stream_id}:${topic.toLowerCase()}`;
}

function should_check_drift_client_side(stream_id: number, topic: string): boolean {
    const key = get_topic_key(stream_id, topic);
    
    // Check cooldown
    const last_check = recent_checks.get(key);
    if (last_check && Date.now() - last_check < COOLDOWN_MS) {
        return false;
    }
    
    // Probabilistic check to reduce API calls (cost optimization)
    if (Math.random() > CHECK_PROBABILITY) {
        return false;
    }
    
    return true;
}

export async function check_for_drift(
    stream_id: number,
    topic: string,
): Promise<void> {
    console.log("[TopicDrift] check_for_drift called", {stream_id, topic});
    
    // Client-side filtering first
    if (!should_check_drift_client_side(stream_id, topic)) {
        console.log("[TopicDrift] Skipped by client-side filter");
        return;
    }
    
    const key = get_topic_key(stream_id, topic);
    recent_checks.set(key, Date.now());
    
    console.log("[TopicDrift] Making API request...");
    
    try {
        const response = await channel.get({
            url: "/json/topic_drift",
            data: {
                stream_id,
                topic_name: topic,
            },
        });
        
        const data = response as TopicDriftResponse;
        console.log("[TopicDrift] API response:", data);
        
        if (data.checked && data.has_drift && data.suggested_title) {
            // Check if this suggestion was already dismissed
            const dismissed_title = dismissed_suggestions.get(key);
            if (dismissed_title === data.suggested_title) {
                console.log("[TopicDrift] Suggestion was previously dismissed");
                return;
            }
            
            console.log("[TopicDrift] Showing drift suggestion banner!");
            show_drift_suggestion(stream_id, topic, data.suggested_title, data.confidence ?? 0);
        } else {
            console.log("[TopicDrift] No drift detected or not checked", {
                checked: data.checked,
                has_drift: data.has_drift,
                suggested_title: data.suggested_title,
            });
        }
    } catch (error) {
        console.error("[TopicDrift] API call failed:", error);
    }
}

function show_drift_suggestion(
    stream_id: number,
    current_topic: string,
    suggested_title: string,
    _confidence: number,
): void {
    // Remove any existing drift banner
    clear_drift_banner();
    
    const $banner = $(
        render_topic_drift_banner({
            banner_type: compose_banner.INFO,
            classname: "topic_drift_suggestion",
            current_topic,
            suggested_title,
        }),
    );
    
    // Add event handlers
    $banner.find(".accept-suggestion").on("click", () => {
        accept_suggestion(stream_id, current_topic, suggested_title);
        clear_drift_banner();
    });
    
    $banner.find(".dismiss-suggestion").on("click", () => {
        dismiss_suggestion(stream_id, current_topic, suggested_title);
        clear_drift_banner();
    });
    
    // Append to compose banners area
    compose_banner.append_compose_banner_to_banner_list($banner, $("#compose_banners"));
}

function accept_suggestion(
    stream_id: number,
    current_topic: string,
    new_topic: string,
): void {
    // Use the message edit API to rename the topic
    // Get the first message ID in the topic and rename
    message_edit.with_first_message_id(
        stream_id,
        current_topic,
        (message_id) => {
            if (message_id === undefined) {
                // No messages in topic, nothing to rename
                return;
            }
            // Rename all messages in the topic
            message_edit.move_topic_containing_message_to_stream(
                message_id,
                undefined,  // Keep same stream
                new_topic,
                false,      // Don't send notification to new thread
                false,      // Don't send notification to old thread
                "change_all",
            );
        },
    );
}

function dismiss_suggestion(
    stream_id: number,
    current_topic: string,
    suggested_title: string,
): void {
    const key = get_topic_key(stream_id, current_topic);
    dismissed_suggestions.set(key, suggested_title);
}

export function clear_drift_banner(): void {
    $(".topic_drift_suggestion").remove();
}

/**
 * Called after a message is successfully sent to a stream topic.
 * This is the main entry point for drift detection.
 */
export function on_message_sent(stream_id: number, topic: string): void {
    console.log("[TopicDrift] on_message_sent triggered", {stream_id, topic});
    // Fire and forget - don't block the message send flow
    void check_for_drift(stream_id, topic);
}
