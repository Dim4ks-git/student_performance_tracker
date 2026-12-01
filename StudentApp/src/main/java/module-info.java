module com.agile.studentapp {
    requires javafx.controls;
    requires javafx.fxml;

    requires org.controlsfx.controls;
    requires com.dlsc.formsfx;
    requires net.synedra.validatorfx;
    requires javafx.graphics;
    requires json.simple;

    opens com.agile.studentapp to javafx.fxml;
    exports com.agile.studentapp;
}