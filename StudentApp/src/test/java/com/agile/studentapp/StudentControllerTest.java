package com.agile.studentapp;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import javafx.application.Platform;
import javafx.scene.control.Spinner;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;

public class StudentControllerTest {

    @BeforeAll
    static void initToolkit() {
        Platform.startup(() -> {});
    }

    @AfterAll
    static void shutdownToolkit() {
        Platform.exit();
    }

    @Test
    public void testSpinner() throws Exception {
        FutureTask<Integer> task = new FutureTask<>(() -> {
            Spinner<Integer> spinner = new Spinner<>(14, 21, 16);
            return spinner.getValue();
        });
        Platform.runLater(task);
        assertEquals(16, task.get(10, TimeUnit.SECONDS).intValue());
    }

}
